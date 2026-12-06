from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from app.agents.harness import Models
from app.main import create_app
from app.models.contracts import EnergyTask, ScheduleBlock, SimulationRequest
from app.tools.energy_scheduler_engine import CAMPUS
from app.tools.whatif_simulator_engine import calculate
from httpx import ASGITransport, AsyncClient
from pydantic_ai.models.test import TestModel


@pytest.mark.anyio
async def test_simulation_uses_code_for_numbers_and_strong_model_for_advice(tmp_path):
    fast = TestModel(call_tools=[], custom_output_text="wrong tier")
    strong = TestModel(call_tools=[], custom_output_text="把竞赛准备移到周三。")
    app = create_app(tmp_path, Models(fast, strong))
    store = app.state.harness.store
    monday = datetime(2027, 3, 8, 8, tzinfo=CAMPUS)
    course = ScheduleBlock(
        id=uuid4(), title="课程", kind="class", start=monday, end=monday + timedelta(hours=2), credits=1
    )
    exam = ScheduleBlock(
        id=uuid4(), title="考试", kind="exam", start=monday + timedelta(hours=1), end=course.end
    )
    task = EnergyTask(
        id=uuid4(),
        title="阅读",
        estimated_minutes=60,
        cognitive_load="low",
        deadline=monday + timedelta(days=1),
    )
    store.save(
        [("block", b.id, b.model_dump(mode="json")) for b in [course, exam]]
        + [("task", task.id, task.model_dump(mode="json")), ("profile", "me", {"daily_energy_budget": 330})]
    )
    payload = {
        "week_start": "2027-03-08",
        "additions": [
            dict(
                title="备赛",
                weekly_contact_minutes=120,
                weekly_study_minutes=180,
                cognitive_load="high",
                duration_weeks=4,
                credits=4,
            )
        ],
    }
    before = store.snapshot("task", "block")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost") as client:
        response = await client.post("/api/simulate", json=payload)
    assert response.status_code == 200
    report = response.json()
    assert report["baseline"] == dict(weekly_free_study_hours=94, high_load_days=0, weekly_rest_hours=56)
    assert report["scenario"] == dict(weekly_free_study_hours=89, high_load_days=1, weekly_rest_hours=56)
    assert report["delta"] == dict(weekly_free_study_hours=-5, high_load_days=1, weekly_rest_hours=0)
    assert report["advice"] == "把竞赛准备移到周三。"
    assert store.snapshot("task", "block") == before
    payload["additions"][0]["weekly_study_minutes"] = 6900
    extreme = calculate(SimulationRequest(**payload), [task], [course, exam], 330)
    assert extreme.delta.weekly_rest_hours < 0 and extreme.scenario.weekly_rest_hours >= 0
