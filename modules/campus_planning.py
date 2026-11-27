"""Campus-local time, candidate polls and area-based walking estimates."""
from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from hashlib import sha256
import json
from math import ceil, isfinite, sqrt
import re

from modules.schedule import courses_in_week, get_all_courses
from modules.schedule_import import CAMPUS_TZ, WEEKDAYS

AVAILABLE, MAYBE, BUSY = "可来", "待定", "不能来"
VOTES = (AVAILABLE, MAYBE, BUSY)
SLOT_FORMAT = "%Y-%m-%d %H:%M"
MAX_SLOTS = 8

CAMPUSES = {
    "深理工 · 光明主校区": (47.69664, "规划校园建设用地", "https://www.sz.gov.cn/attachment/0/717/717935/8230082.pdf"),
    "深理工 · 明珠校区": (100 / 15, "校方公布占地约 100 亩", "https://cme.suat-sz.edu.cn/info/1024/1205.htm"),
}
WALK_SPANS = {"同一片区": (0.15, 0.35), "穿过部分校区": (0.35, 0.70), "横跨校区": (0.70, 1.25)}


@dataclass(frozen=True)
class MeetingPoll:
    title: str
    starts: tuple[datetime, ...]
    minutes: int

    def __post_init__(self) -> None:
        if not isinstance(self.title, str) or not 1 <= len(self.title.strip()) <= 60:
            raise ValueError("请填 1–60 字的活动名称。")
        if type(self.minutes) is not int or not 10 <= self.minutes <= 240:
            raise ValueError("活动时长须为 10–240 分钟。")
        if not 2 <= len(self.starts) <= MAX_SLOTS or len(set(self.starts)) != len(self.starts):
            raise ValueError(f"请填 2–{MAX_SLOTS} 个不同的候选时间。")
        if any(item.tzinfo != CAMPUS_TZ or item.year >= 9999 for item in self.starts):
            raise ValueError("候选时间需使用北京时间。")

    def invitation(self) -> str:
        return _encode("UL1", [self.title, self.minutes, [dt.strftime(SLOT_FORMAT) for dt in self.starts]])

    def reply(self, votes: tuple[str, ...], participant: str) -> str:
        if len(votes) != len(self.starts) or any(value not in VOTES for value in votes):
            raise ValueError("请为每个候选时段选择一个状态。")
        poll_id = self._id()
        voter = sha256(f"{poll_id}:{participant}".encode()).hexdigest()[:20]
        return _encode("UR1", [poll_id, voter, [VOTES.index(vote) for vote in votes]])

    def _id(self) -> str:
        return sha256(self.invitation().encode()).hexdigest()[:20]


def make_poll(title: str, minutes: int, lines: list[str]) -> MeetingPoll:
    try:
        starts = tuple(datetime.strptime(line.strip(), SLOT_FORMAT).replace(tzinfo=CAMPUS_TZ)
                       for line in lines if line.strip())
    except (ValueError, AttributeError, TypeError) as exc:
        raise ValueError("每行填写一个北京时间，例如 2026-11-28 14:30。") from exc
    return MeetingPoll(title.strip() if isinstance(title, str) else title, starts, minutes)


def read_invitation(code: str) -> MeetingPoll:
    data = _decode("UL1", code)
    if len(data) != 3 or not isinstance(data[2], list):
        raise ValueError("邀约码中的候选时间无效。")
    return make_poll(*data)


def tally_replies(poll: MeetingPoll, codes: list[str]) -> tuple[int, list[tuple[int, int, int]], list[int]]:
    replies, invalid = _valid_replies(poll, codes)
    counts = [tuple(sum(votes[slot] == i for votes, _ in replies.values()) for i in range(3))
              for slot in range(len(poll.starts))]
    return len(replies), counts, invalid


def merge_poll_replies(poll: MeetingPoll, current: list[str], additions: list[str]) -> tuple[list[str], list[int]]:
    replies, invalid = _valid_replies(poll, [*current, *additions])
    return [code for _, code in replies.values()], [index - len(current) for index in invalid if index > len(current)]


def _valid_replies(poll: MeetingPoll, codes: list[str]) -> tuple[dict, list[int]]:
    replies = {}
    invalid = []
    poll_id = poll._id()
    for index, code in enumerate(codes, 1):
        try:
            identity, participant, votes = _decode("UR1", code)
            if (identity != poll_id or not isinstance(participant, str) or not re.fullmatch(r"[a-f0-9]{20}", participant)
                    or not isinstance(votes, list) or len(votes) != len(poll.starts)
                    or any(type(vote) is not int or not 0 <= vote < len(VOTES) for vote in votes)):
                raise ValueError
        except (ValueError, TypeError):
            invalid.append(index)
        else:
            replies[participant] = (votes, code)
    return replies, invalid


def _encode(prefix: str, data: list) -> str:
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    return prefix + "." + base64.urlsafe_b64encode(body).decode().rstrip("=")


def _decode(prefix: str, code: str) -> list:
    code = code.strip()
    if len(code) > 2048 or not code.startswith(prefix + "."):
        raise ValueError("请粘贴有效的 UniLife 代码。")
    body = code[len(prefix) + 1:]
    try:
        data = json.loads(base64.b64decode(body + "=" * (-len(body) % 4), altchars=b"-_", validate=True))
    except (binascii.Error, ValueError, RecursionError) as exc:
        raise ValueError("UniLife 代码内容无效。") from exc
    if not isinstance(data, list):
        raise ValueError("UniLife 代码格式无效。")
    return data


def _courses_on(day: date, courses: list[dict]):
    weekday = WEEKDAYS[day.weekday()]
    for course in courses_in_week(courses, day):
        if course["weekday"] != weekday:
            continue
        try:
            start_text, end_text = course["time"].split("-", 1)
            start = datetime.combine(day, time.fromisoformat(start_text), CAMPUS_TZ)
            end = datetime.combine(day, time.fromisoformat(end_text), CAMPUS_TZ)
            yield course["course"], (start, end) if end > start else None
        except (ValueError, TypeError):
            yield course["course"], None


def suggest_availability(poll: MeetingPoll) -> list[tuple[str, str]]:
    return slot_availability([(start, start + timedelta(minutes=poll.minutes)) for start in poll.starts])


def propose_poll(title: str, minutes: int, first: date, last: date, from_hour: int, to_hour: int,
                 now: datetime, buffer: int) -> MeetingPoll:
    if not now.date() <= first <= last <= first + timedelta(days=13):
        raise ValueError("请选择从今天起、跨度不超过 14 天的日期区间。")
    if not 0 <= from_hour < to_hour <= 24 or not 10 <= minutes <= 240 or not 0 <= buffer <= 60:
        raise ValueError("请核对小时范围、10–240 分钟的会议时长和 0–60 分钟的通勤预留。")
    duration = timedelta(minutes=minutes)
    gap = timedelta(minutes=buffer)
    starts = []
    for offset in range((last - first).days + 1):
        morning = datetime.combine(first + timedelta(days=offset), time.min, CAMPUS_TZ)
        for minute in range(from_hour * 60, to_hour * 60 - minutes + 1, 30):
            start = morning + timedelta(minutes=minute)
            if start >= now:
                starts.append(start)
    availability = slot_availability([(start - gap, start + duration + gap) for start in starts])
    preferred, alternatives, seen = [], [], set()
    for start, (state, _) in zip(starts, availability):
        if state == BUSY:
            continue
        if start.date() not in seen:
            preferred.append(start)
            seen.add(start.date())
        else:
            alternatives.append(start)
    choices = (preferred + alternatives)[:min(5, MAX_SLOTS)]
    if len(choices) < 2:
        raise ValueError("可用候选不足两个，请扩大时间范围或调整会议时长。")
    return MeetingPoll(title, tuple(sorted(choices)), minutes)


def slot_availability(slots, courses=None) -> list[tuple[str, str]]:
    courses = get_all_courses() if courses is None else courses
    if not courses:
        return [(MAYBE, "请确认个人行程。") for _ in slots]
    calendars = {}
    suggestions = []
    for start, end in slots:
        known = []
        has_unknown = False
        for day in dict.fromkeys((start.date(), (end - timedelta(microseconds=1)).date())):
            if day not in calendars:
                calendars[day] = list(_courses_on(day, courses))
            for title, span in calendars[day]:
                if span is None:
                    has_unknown = True
                elif start < span[1] and span[0] < end:
                    known.append(title)
        if known:
            suggestions.append((BUSY, "与课表冲突：" + "、".join(dict.fromkeys(known))))
        elif has_unknown:
            suggestions.append((MAYBE, "当天有节次课，需确认具体时钟。"))
        else:
            suggestions.append((AVAILABLE, "已导入课表在此时段无课。"))
    return suggestions


def next_course(after: datetime) -> tuple[str, datetime] | None:
    courses = get_all_courses()
    if not courses:
        return None
    for offset in range(8):
        day = after.date() + timedelta(days=offset)
        candidates = [(title, span[0]) for title, span in _courses_on(day, courses)
                      if span is not None and span[0] > after]
        if candidates:
            return min(candidates, key=lambda course: course[1])
    return None


def estimated_walk(area_wan_m2: float, span: str, speed: int, trips: int) -> tuple[int, int]:
    if not isfinite(area_wan_m2) or not 0.1 <= area_wan_m2 <= 1000:
        raise ValueError("请填 0.1–1000 万平方米的校区占地面积。")
    if not 30 <= speed <= 140 or trips not in (1, 2) or span not in WALK_SPANS:
        raise ValueError("请填写 30–140 米/分钟的步速和有效的路线范围。")
    scale = sqrt(area_wan_m2 * 10_000) * 1.2 * trips / speed
    return tuple(ceil(scale * factor) for factor in WALK_SPANS[span])


@dataclass(frozen=True)
class ArrivalPlan:
    status: str
    fastest_arrival: datetime
    conservative_arrival: datetime
    latest_departure: datetime
    conservative_slack: int


def plan_arrival(start: datetime, deadline: datetime, walk: tuple[int, int], activity: int, buffer: int) -> ArrivalPlan:
    low, high = walk
    if not 0 <= low <= high or activity < 0 or buffer < 0:
        raise ValueError("步行区间、办事时长和预留时长须为有效的非负分钟数。")
    fast = start + timedelta(minutes=low + activity + buffer)
    conservative = start + timedelta(minutes=high + activity + buffer)
    status = "按估算赶得上" if conservative <= deadline else "时间偏紧" if fast <= deadline else "按估算赶不上"
    return ArrivalPlan(status, fast, conservative, deadline - timedelta(minutes=high + activity + buffer),
                       int((deadline - conservative).total_seconds() // 60))
