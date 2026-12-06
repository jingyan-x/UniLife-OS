from datetime import date, datetime
from uuid import uuid4

import pytest

from app.models.contracts import EnergyTask, ScheduleBlock, SimulationRequest
from app.storage.local import Store
from app.tools.energy_scheduler_engine import schedule_tasks
from app.tools.whatif_simulator_engine import simulate_snapshot


def test_term_refresh_is_idempotent_and_feeds_real_engines(tmp_path):
    from app.tools.suat_edu.adapter import SUATAdapter, Term
    from app.tools.suat_edu.sync import reconcile

    store = Store(tmp_path)
    manual = ScheduleBlock(
        id=uuid4(),
        title="数学",
        kind="class",
        start="2027-03-08T13:00:00+08:00",
        end="2027-03-08T14:00:00+08:00",
    )
    store.save(
        [
            ("block", manual.id, manual.model_dump(mode="json")),
            ("profile", "me", {"daily_energy_budget": 600}),
        ]
    )
    term = Term(start=date(2027, 3, 8), weeks=4)
    adapter = SUATAdapter()

    def sync(clock, apply=True, term=term):
        csv = (
            f"课程名称,星期,上课时间,周次,地点,课程代码,学分\n数学,周一,{clock},1-4(单周),A201,M101,2\n"
        )
        rows = adapter.blocks(csv.encode(), term)
        return reconcile(store, adapter.school, term, rows, apply=apply)

    assert sync("08:00-10:00").added == 2
    rev = store.snapshot()[0]
    assert sync("08:00-10:00").added == 0
    assert store.snapshot()[0] == rev
    sync("08:00-10:00", term=Term(start=date(2027, 9, 6), weeks=4))
    preview = sync("09:00-11:00", False)
    assert preview.added == preview.removed == 2
    sync("09:00-11:00")
    assert store.get("block", manual.id) == manual.model_dump(mode="json")
    blocks = [ScheduleBlock.model_validate(b) for b in store.snapshot("block")[1]["block"]]
    assert len(blocks) == 5
    morning = datetime.fromisoformat("2027-03-08T09:00:00+08:00")
    task = EnergyTask(
        id=uuid4(),
        title="准备报告",
        estimated_minutes=30,
        cognitive_load="low",
        deadline=morning.replace(hour=14),
    )
    assert schedule_tasks([task], blocks, [], 600, morning)[0][0].start == morning.replace(hour=11)
    trial = SimulationRequest(
        week_start=term.start,
        additions=[
            dict(
                title="备赛",
                weekly_contact_minutes=0,
                weekly_study_minutes=60,
                cognitive_load="low",
                duration_weeks=1,
            )
        ],
    )
    assert simulate_snapshot(store, trial).baseline.weekly_free_study_hours == 93


def test_periods_and_one_off_changes_are_grounded_in_the_selected_term():
    from app.tools.suat_edu.adapter import SUATAdapter, Term, MissingPeriods

    adapter = SUATAdapter()
    term = Term(start=date(2027, 3, 8), weeks=2)
    payload = (
        "课程名称,星期,节次,周次,日期\n写作,周二,第1-2、4节,2,\n研讨,,16:00-17:00,,2027-03-11\n".encode()
    )
    with pytest.raises(MissingPeriods) as missing:
        adapter.blocks(payload, term)
    assert missing.value.periods == [1, 2, 4]
    term = Term(
        start=term.start, weeks=2, periods={1: "08:00-08:45", 2: "08:55-09:40", 4: "11:00-11:45"}
    )
    blocks = adapter.blocks(payload, term)
    assert sorted(b.start.isoformat()[:16] for b in blocks.values()) == [
        "2027-03-11T16:00",
        "2027-03-16T08:00",
        "2027-03-16T08:55",
        "2027-03-16T11:00",
    ]
    with pytest.raises(ValueError, match="超出了所选学期"):
        adapter.blocks(payload.replace(b"2027-03-11", b"2028-03-11"), term)


def test_even_a_manual_block_with_the_same_id_cannot_be_claimed(tmp_path):
    from app.tools.suat_edu.adapter import SUATAdapter, Term
    from app.tools.suat_edu.sync import reconcile
    from app.storage.local import Conflict

    term = Term(start=date(2027, 3, 8), weeks=1)
    blocks = SUATAdapter().blocks("课程名称,星期,时间\n数学,周一,09:00-10:00".encode(), term)
    key, block = next(iter(blocks.items()))
    manual = block.model_copy(update={"school": None, "term_start": None, "title": "我的数学课"})
    store = Store(tmp_path)
    store.save([("block", key, manual.model_dump(mode="json"))])
    with pytest.raises(Conflict):
        reconcile(store, "suat", term, blocks, apply=True)
    assert store.get("block", key) == manual.model_dump(mode="json")


def test_selected_exam_and_grade_projection_is_idempotent_and_local(tmp_path):
    from app.tools.suat_edu.academic import Exam, Grade, projection
    from app.tools.suat_edu.adapter import SUATAdapter
    from app.tools.suat_edu.browser import BrowserTable

    store = Store(tmp_path)
    exam = Exam(course="课 A", day="2027-03-10", start="09:00", end="11:00", location="楼 A", seat="6")
    grade = Grade(term="2026-2027-1", course="课 B", grade="优秀", credits="2")
    assert projection(store, [exam], [grade])["updated"] == {"exams": 1, "grades": 1}
    rev = store.snapshot()[0]
    assert projection(store, [exam], [grade])["updated"] == {"exams": 0, "grades": 0}
    assert store.snapshot()[0] == rev
    projection(store, [exam.model_copy(update={"location": "楼 B"})], [])
    blocks = store.snapshot("block")[1]["block"]
    assert len(blocks) == 1 and blocks[0]["location"] == "楼 B" and "seat" not in blocks[0]
    item = store.assets()[0]
    assert item["origin"] == "suat" and item["fields"]["课 B·成绩"] == "优秀"
    assert "优秀" in (store.root / "uploads" / item["file_id"]).read_text(encoding="utf-8-sig")
    adapter = SUATAdapter()
    assert (
        adapter.infer_term(
            BrowserTable("课程名称,星期,时间\n数学,周一,08:00-10:00".encode(), "2027-03-08"), None
        )
        is None
    )


@pytest.mark.anyio
async def test_cancelled_or_invalid_refresh_cannot_remove_existing_classes(tmp_path):
    import asyncio
    from app.tools.suat_edu.adapter import SUATAdapter, Term
    from app.tools.suat_edu.sync import SchoolSync, reconcile

    class Pending(SUATAdapter):
        received = b""

        def capture(self, cancelled, connected):
            connected.set()
            if not self.received:
                cancelled.wait(2)
            return self.received

    adapter = Pending()
    store = Store(tmp_path)
    term = Term(start=date(2027, 3, 8), weeks=1)
    blocks = adapter.blocks("课程名称,星期,时间\n数学,周一,10:00-11:00".encode(), term)
    reconcile(store, "suat", term, blocks, apply=True)
    before = store.snapshot("block")
    sync = SchoolSync(store, adapter)
    sync.start(term)
    await sync.close()
    assert store.snapshot("block") == before
    adapter.received = "课程名称,星期,时间\n数学,周一,时间不明".encode()
    sync = SchoolSync(store, adapter)
    sync.start(term)
    await asyncio.gather(*sync.tasks)
    assert sync.status().state == "failed" and store.snapshot("block") == before
