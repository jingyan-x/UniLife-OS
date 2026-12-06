import json
from datetime import date, timedelta
from uuid import uuid4

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from app.agents.harness import Models, RequestError
from app.main import create_app
from app.models.contracts import AgentRequest, ApprovalDecision, EnergyTask, SimulationRequest
from app.tools.calendar import schedule_view
from app.tools.energy_scheduler_engine import day_start, schedule_tasks
from app.tools.suat_edu.adapter import SUATAdapter, Term
from app.tools.suat_edu.sync import reconcile
from app.tools.whatif_simulator_engine import simulate_snapshot


@pytest.mark.anyio
@pytest.mark.parametrize("decision", ["confirm", "cancel", "stale", "invalid"])
async def test_course_assessment_is_scoped_confirmed_and_shared_with_planners(tmp_path, decision):
    monday = date(2027, 3, 8)
    calls = []

    def rate(messages, info):
        payload = json.loads(messages[-1].parts[-1].content)
        calls.append(payload)
        assert payload == {"major": "计算机", "grade": "大一", "courses": [
            {"ref": 1, "title": "离散数学", "credits": None, "weekly_minutes": 80},
        ]}
        answer = {"ratings": [{"ref": 2 if decision == "invalid" else 1, "load": "high",
                               "reason": "课程涉及抽象推理；未提供教学大纲。"}]}
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, answer)])

    models = Models("unused", FunctionModel(rate))
    h = create_app(tmp_path, models).state.harness
    profile = dict(id=str(uuid4()), major="计算机", grade="大一", college="工学院", name="个人姓名",
                   student_id="个人学号", daily_energy_budget=200, goals=[])
    h.store.save([("profile", "me", profile)])
    term = Term(start=monday, weeks=2)
    adapter = SUATAdapter()
    csv = ("课程名称,星期,上课时间,周次,地点,教师\n离散数学,周一,08:30-09:10,1-2,A201,个人教师\n"
           "离散数学,周一,09:15-09:55,1-2,A201,个人教师\n")

    def sync(source):
        return reconcile(h.store, "suat", term, adapter.blocks(source.encode(), term), apply=True)

    assert sync(csv).added == 4
    scenario = SimulationRequest(week_start=monday, additions=[dict(
        title="备赛", cognitive_load="low", weekly_contact_minutes=0, weekly_study_minutes=60, duration_weeks=1)])
    assert simulate_snapshot(h.store, scenario).baseline.high_load_days == 0

    def start(week):
        return h.start(AgentRequest(request_id=uuid4(), action="assess_course_load", view_week=week))

    run = start(monday)
    async for frame in run.stream(0):
        event = json.loads(frame.split(b"data: ")[1])
        if event["type"] == "hitl_required":
            assert len(event["payload"]["diff"]) == 1
            assert "高负荷" in event["payload"]["diff"][0]["after"]
            assert not h.store.snapshot("course_load")[1]["course_load"]
            ticket = next(iter(run.tickets))
            body = ApprovalDecision(run_id=run.id, revision=event["payload"]["revision"],
                                    decision="cancel" if decision == "cancel" else "confirm")
            if decision == "stale":
                h.store.save([("profile", "me", profile)])
                with pytest.raises(RequestError):
                    h.decide(ticket, body)
            else:
                h.decide(ticket, body)

    assert len(calls) == 1
    if decision != "confirm":
        assert not h.store.snapshot("course_load")[1]["course_load"]
        assert event["type"] == ("done" if decision == "cancel" else "error")
        return
    assert event["payload"]["status"] == "completed"
    assert sync(csv).updated == 0
    assert sync(csv.replace("09:15-09:55", "09:20-10:00")).added == 2
    store = create_app(tmp_path, models).state.harness.store
    next_week = monday + timedelta(days=7)
    view = schedule_view(store, next_week, next_week + timedelta(days=7))
    blocks = view.blocks
    assert len(blocks) == 2 and all(b.cognitive_load == "high" and view.course_load_reasons[b.course_id] for b in blocks)
    # Scheduling adds recovery after high-load teaching. What-if counts weighted minutes.
    task = EnergyTask(id=uuid4(), title="复习", estimated_minutes=20, cognitive_load="low",
                      deadline=day_start(next_week + timedelta(days=2)))
    placed, buffers, _, _ = schedule_tasks([task], blocks, [], 200, day_start(next_week))
    assert placed[0].start.date() == next_week + timedelta(days=1)
    assert any(b.start == blocks[-1].end for b in buffers)
    assert simulate_snapshot(store, scenario).baseline.high_load_days == 1
    already_rated = start(next_week)
    await already_rated.worker
    assert not already_rated.tickets and len(calls) == 1
    assert json.loads(already_rated.events[-1][1])["payload"]["status"] == "completed"
