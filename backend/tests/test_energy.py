import json
from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from app.agents.energy import TaskDraft
from app.agents.harness import Models
from app.main import create_app
from app.models.contracts import (
    AgentRequest,
    ApprovalDecision,
    EnergyTask,
    ScheduleBlock,
)
from app.tools.energy_scheduler_engine import (
    CAMPUS,
    reschedule_overdue_tasks,
    schedule_tasks,
)
from pydantic import ValidationError
from pydantic_ai.models.test import TestModel


def test_buffer_budget_and_dependencies():
    now = datetime(2027, 3, 8, 8, tzinfo=CAMPUS)
    exam = ScheduleBlock(id=uuid4(), title="期中考试", kind="exam", start=now, end=now + timedelta(hours=1))
    parent = EnergyTask(
        id=uuid4(),
        title="准备数据",
        cognitive_load="high",
        estimated_minutes=30,
        deadline=now + timedelta(days=1),
    )
    child = parent.model_copy(
        update={
            "id": uuid4(),
            "title": "写摘要",
            "depends_on": [parent.id],
            "deadline": now + timedelta(days=2),
        }
    )
    args = ([child, parent], [exam], [], 270, now)
    placed, buffers, blocked, _ = schedule_tasks(*args)
    assert not blocked and len(placed) == 2
    assert placed[0].task_id == parent.id and placed[0].start == exam.end + timedelta(minutes=30)
    assert buffers[0].end == placed[0].start and placed[1].start.date() > now.date()
    assert schedule_tasks(*args)[0] == placed
    assert not schedule_tasks([parent], [exam], [], 10, now)[0]


def test_overdue_spreads_and_vague_task_needs_starter():
    now = datetime(2027, 3, 8, 8, tzinfo=CAMPUS)
    task = EnergyTask(
        id=uuid4(),
        title="写实验报告",
        cognitive_load="high",
        estimated_minutes=120,
        micro_starter={"action": "写出实验目的和目录", "minutes": 10},
        deadline=now - timedelta(days=1),
    )
    blocks, _, blocked, _ = reschedule_overdue_tasks([task], [], 180, now)
    assert not blocked and len({b.start.date() for b in blocks}) == 2
    assert sum((b.end - b.start).total_seconds() / 60 for b in blocks) == 120
    with pytest.raises(ValidationError):
        TaskDraft(**(task.model_dump() | {"estimated_minutes": 30, "micro_starter": None}), vague=True)
    cyclic = task.model_copy(update={"depends_on": [task.id]})
    assert not schedule_tasks([cyclic], [], [], 180, now)[0]


@pytest.mark.anyio
async def test_overdue_agent_preserves_deadline_and_only_replaces_slots_on_confirmation(tmp_path):
    fast = TestModel(call_tools=[], custom_output_args={"engine": "reschedule_overdue_tasks"})
    h = create_app(tmp_path, Models(fast, fast)).state.harness
    now = datetime.now(CAMPUS)
    task = EnergyTask(
        id=uuid4(),
        title="复习",
        deadline=now - timedelta(days=1),
        estimated_minutes=40,
        cognitive_load="medium",
    )
    h.store.save(
        [
            (
                "profile",
                "me",
                {
                    "id": str(uuid4()),
                    "grade": "大二",
                    "college": "A",
                    "major": "B",
                    "goals": [],
                    "daily_energy_budget": 120,
                },
            ),
            ("task", task.id, task.model_dump(mode="json")),
        ]
    )
    run = h.start(AgentRequest(request_id=uuid4(), text="重新安排逾期的任务"))
    async for frame in run.stream(0):
        event = json.loads(frame.split(b"data: ")[1])
        if event["type"] == "hitl_required":
            assert not h.store.snapshot("block")[1]["block"]
            h.decide(
                next(iter(run.tickets)),
                ApprovalDecision(run_id=run.id, revision=event["payload"]["revision"], decision="confirm"),
            )
    assert event["type"] == "done"
    rows = h.store.snapshot("block", "task")[1]
    assert rows["task"] == [task.model_dump(mode="json")]
    assert rows["block"] and all(datetime.fromisoformat(b["start"]) >= now for b in rows["block"])
