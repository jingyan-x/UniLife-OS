import json
from uuid import uuid4

import pytest
from app.agents.harness import Models
from app.main import create_app
from app.models.contracts import AgentRequest, ApprovalDecision
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel


@pytest.mark.anyio
@pytest.mark.parametrize("case", ["approved", "irrelevant", "bad_date"])
async def test_notice_filters_and_backtracks(tmp_path, case):
    def respond(messages, info):
        tool = info.output_tools[0]
        if "engine" in tool.parameters_json_schema["properties"]:
            output = {"engine": "notice"}
        else:
            assert "计算机学院" in str(messages)
            output = dict(
                id=str(uuid4()),
                title="报名",
                is_relevant=case != "irrelevant",
                relevance_reason="核对学院",
                deadline_evidence="报名于2027年3月10日16:00截止",
                deadline="2027-03-10T16:00:00+08:00" if case != "bad_date" else "2027-03-11T16:00:00+08:00",
                prerequisites=[]
                if case == "irrelevant"
                else [dict(action="请学院盖章", evidence="需学院盖章", suggested_lead_days=2)],
            )
        return ModelResponse(parts=[ToolCallPart(tool.name, output)])

    model = FunctionModel(respond)
    h = create_app(tmp_path, Models(model, model)).state.harness
    h.store.save(
        [
            (
                "profile",
                "me",
                {
                    "id": str(uuid4()),
                    "grade": "大一",
                    "college": "计算机学院",
                    "major": "CS",
                    "goals": [],
                    "daily_energy_budget": 300,
                },
            )
        ]
    )
    run = h.start(AgentRequest(request_id=uuid4(), text="报名于2027年3月10日16:00截止，需学院盖章。"))
    async for frame in run.stream(0):
        event = json.loads(frame.split(b"data: ")[1])
        if event["type"] == "hitl_required":
            card = event["payload"]
            assert not h.store.snapshot("task")[1]["task"]
            h.decide(
                next(iter(run.tickets)),
                ApprovalDecision(run_id=run.id, revision=card["revision"], decision="confirm"),
            )
    records = h.store.snapshot("task", "notice")[1]
    if case == "approved":
        assert len(records["task"]) == 2
        early = next(t for t in records["task"] if not t["depends_on"])
        assert early["deadline"].startswith("2027-03-08T16:00")
        assert any(t["depends_on"] == [early["id"]] for t in records["task"])
    elif case == "irrelevant":
        assert records["notice"][0]["is_relevant"] is False and not records["task"] and not run.tickets
    else:
        assert event["type"] == "error" and not records["task"] and not run.tickets
