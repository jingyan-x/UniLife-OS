from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import TypeAdapter, ValidationError

from app.main import app
from app.models.contracts import (
    AgentEvent, AgentRequest, AssetItem, EnergyTask, NoticeIntel, SimulationRequest,
    StudentProfile, WhatIfSimulationResult,
)


@pytest.mark.parametrize("origin", ["http://localhost:5173", "http://127.0.0.1:5173"])
@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_health_is_readable_from_the_dev_workbench(origin):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/health", headers={"Origin": origin})
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "service": "unilife", "api_version": "1"}
        assert response.headers["access-control-allow-origin"] == origin
        preflight = await client.options("/api/health", headers={"Origin": origin, "Access-Control-Request-Method": "GET"})
        assert preflight.status_code == 200
        assert preflight.headers["access-control-allow-origin"] == origin
        foreign = await client.get("/api/health", headers={"Origin": "https://outside.example"})
        assert "access-control-allow-origin" not in foreign.headers


def test_domain_contracts_expose_version_one_fields():
    for model, required in [
        (StudentProfile, {"grade", "college", "major", "goals", "daily_energy_budget"}),
        (AssetItem, {"id", "file_id", "kind", "fields"}),
        (EnergyTask, {"deadline", "cognitive_load", "micro_starter", "depends_on"}),
        (NoticeIntel, {"is_relevant", "prerequisites"}),
        (WhatIfSimulationResult, {"baseline", "scenario", "delta", "advice"}),
    ]:
        assert required <= model.model_json_schema()["properties"].keys()


def test_large_task_requires_a_short_starter_and_a_zoned_deadline():
    sample = dict(id=uuid4(), title="Lab report", deadline="2026-12-10T17:00:00+08:00",
                  estimated_minutes=90, cognitive_load="high")
    with pytest.raises(ValidationError):
        EnergyTask(**sample)
    task = EnergyTask(**sample, micro_starter={"action": "Create the outline", "minutes": 10})
    for change in ({"deadline": "2026-12-10T17:00:00"}, {"depends_on": [task.id]},
                   {"micro_starter": {"action": "Write introduction", "minutes": 16}}):
        with pytest.raises(ValidationError):
            EnergyTask.model_validate(task.model_dump() | change)


def test_archive_and_simulation_contracts():
    step = {"action": "Collect transcript", "evidence": "Attach your transcript", "suggested_lead_days": 2}
    notice = dict(id=uuid4(), title="Applications", is_relevant=False, relevance_reason="Other college")
    assert NoticeIntel(**notice).prerequisites == []
    with pytest.raises(ValidationError):
        NoticeIntel(**notice, prerequisites=[step])
    addition = dict(title="Design course", weekly_contact_minutes=120, weekly_study_minutes=180,
                    cognitive_load="high", duration_weeks=4)
    with pytest.raises(ValidationError):
        SimulationRequest(week_start="2026-12-08", additions=[addition])
    assert SimulationRequest(week_start="2026-12-07", additions=[addition]).additions[0].duration_weeks == 4
    with pytest.raises(ValidationError):
        AgentRequest(request_id=uuid4())


def test_sse_payloads_are_discriminated_and_keep_token_spacing():
    run_id, task_id = uuid4(), uuid4()
    payloads = {
        "plan": {"steps": ["Check profile"]},
        "tool_start": {"call_id": "call-1", "tool": "read_schedule"},
        "tool_result": {"call_id": "call-1", "ok": True, "summary": "Schedule loaded"},
        "hitl_required": {"task_id": task_id, "revision": 1, "summary": "Add deadline",
                          "diff": [{"field": "deadline", "before": None, "after": "2026-12-10T17:00:00+08:00"}]},
        "token": {"text": " ready\n"},
        "done": {"status": "completed"},
        "error": {"code": "run_failed", "message": "Tool unavailable"},
    }
    adapter = TypeAdapter(AgentEvent)
    for kind, values in payloads.items():
        event = adapter.validate_python({"type": kind, "payload": {"run_id": run_id, **values}})
        assert event.payload.run_id == run_id
        if kind == "token":
            assert event.payload.text == " ready\n"
    with pytest.raises(ValidationError):
        adapter.validate_python({"type": "tool_result", "payload": {"run_id": run_id, "text": "wrong shape"}})
