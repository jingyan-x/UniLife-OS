from datetime import datetime, timedelta
from random import Random

from modules.opportunity_plan import _free_gaps
from modules.personal_timeline import Block
from modules.schedule_import import CAMPUS_TZ


def test_gap_sweep_matches_a_minute_oracle():
    random = Random(20261130)
    origin = datetime(2026, 11, 30, tzinfo=CAMPUS_TZ)
    horizon = 7 * 24 * 60

    for _ in range(300):
        now, cutoff = sorted(random.sample(range(horizon), 2))
        unknown = set(random.sample(range(7), random.randrange(4)))
        occupied = [(start, start + random.randrange(1, 2800))
                    for start in random.sample(range(-600, horizon), random.randrange(1, 24))]

        def at(minute):
            return origin + timedelta(minutes=minute)

        expected = bytearray(horizon)
        for day in set(range(7)) - unknown:
            left = max(now, day * 1440 + 8 * 60)
            right = min(cutoff, day * 1440 + 22 * 60)
            if left < right:
                expected[left:right] = b"\x01" * (right - left)
        for start, end in occupied:
            left, right = max(0, start - 10), min(horizon, end + 10)
            if left < right:
                expected[left:right] = bytes(right - left)

        blocks = sorted(Block(at(start), at(end), "安排", "test") for start, end in occupied)
        unknown_dates = {at(day * 1440).date() for day in unknown}
        actual = bytearray(horizon)
        for start, end in _free_gaps(at(now), at(cutoff), blocks, unknown_dates):
            left = int((start - origin).total_seconds() // 60)
            right = int((end - origin).total_seconds() // 60)
            assert left < right and not any(actual[left:right])
            actual[left:right] = b"\x01" * (right - left)
        assert actual == expected
