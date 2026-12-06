import json
from datetime import datetime
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic_ai.messages import ModelResponse, ToolReturnPart, ToolCallPart, UserPromptPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from app.agents.harness import Models, UniLifeDeps
from app.main import create_app
from app.models.contracts import AgentRequest, ApprovalDecision


UTTERANCE = "我周三晚上要训练"
WINDOW = dict(
    kind="unavailable",
    title="训练",
    evidence=UTTERANCE,
    weekdays=[3],
    start_minute=1080,
    end_minute=1260,
)


def extractor(messages, info):
    text = str(messages[-1].parts[-1].content)
    rows = [WINDOW] if UTTERANCE in text else []
    return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {"items": rows})])


async def chat_reply(messages, _info):
    remembered = any(
        isinstance(p, UserPromptPart) and UTTERANCE in str(p.content)
        for m in messages[:-1]
        for p in m.parts
    )
    yield "你提到过周三训练。" if remembered else "我在听。"


def client(root, strong=chat_reply, fast=extractor):
    app = create_app(root, Models(FunctionModel(fast), FunctionModel(stream_function=strong)))
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost")


async def turn(api, session, text):
    response = await api.post(
        "/api/agent/stream",
        json={
            "request_id": str(uuid4()),
            "session_id": session,
            "text": text,
        },
    )
    response.raise_for_status()
    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    assert events[-1]["type"] == "done", events
    return events


@pytest.mark.anyio
async def test_chat_reopens_with_history_and_independent_memory_decisions(tmp_path):
    async with client(tmp_path) as api:
        session = (await api.post("/api/chat/sessions")).json()["id"]
        events = await turn(api, session, UTTERANCE)
        card = next(e["payload"]["memory"] for e in events if e["type"] == "memory_suggestion")
        path = "/api/chat/memories/" + card["id"]
        assert card["status"] == "pending"
        assert not (await api.get("/api/chat/memories")).json()
        for _ in range(2):
            assert (await api.put(path, json={"decision": "remember"})).json()["status"] == "saved"
    async with client(tmp_path) as reopened:
        events = await turn(reopened, session, "你还记得我刚说什么吗？")
        assert "周三训练" in "".join(e["payload"]["text"] for e in events if e["type"] == "token")
        history = (await reopened.get(f"/api/chat/sessions/{session}")).json()
        assert [t["user_text"] for t in history["turns"]] == [UTTERANCE, "你还记得我刚说什么吗？"]
        assert history["turns"][0]["assistant_text"] == "我在听。"
        assert history["memories"][0]["status"] == "saved"
        other = (await reopened.post("/api/chat/sessions")).json()["id"]
        assert (await reopened.get(f"/api/chat/sessions/{other}")).json()["turns"] == []
        assert (await reopened.put(path, json={"decision": "undo"})).json()["status"] == "undone"
        assert (await reopened.put(path, json={"decision": "remember"})).status_code == 409
        assert not (await reopened.get("/api/chat/memories")).json()


@pytest.mark.anyio
async def test_rule_controls_chat_tool_scheduling_and_conflicts_until_undone(tmp_path, monkeypatch):
    now = datetime.fromisoformat("2027-03-10T18:00:00+08:00")
    monkeypatch.setattr(UniLifeDeps, "now", lambda _: now)

    async def use_scheduler(messages, _info):
        if "重排" in str(messages[-1].parts) and not any(
            isinstance(p, ToolReturnPart) for p in messages[-1].parts
        ):
            yield {0: DeltaToolCall(name="reschedule_overdue_tasks", json_args="{}")}
        else:
            yield "收到。"

    app = create_app(
        tmp_path, Models(FunctionModel(extractor), FunctionModel(stream_function=use_scheduler))
    )
    h = app.state.harness
    task_id, profile_id = uuid4(), uuid4()
    h.store.save(
        [
            (
                "profile",
                "me",
                dict(
                    id=str(profile_id),
                    grade="大二",
                    college="理学院",
                    major="数学",
                    goals=[],
                    daily_energy_budget=600,
                ),
            ),
            (
                "task",
                task_id,
                dict(
                    id=str(task_id),
                    title="整理笔记",
                    estimated_minutes=30,
                    cognitive_load="low",
                    deadline="2027-03-09T12:00:00+08:00",
                ),
            ),
        ]
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost") as api:
        session = (await api.post("/api/chat/sessions")).json()["id"]
        events = await turn(api, session, UTTERANCE)
        item = next(e["payload"]["memory"]["id"] for e in events if e["type"] == "memory_suggestion")
        path = "/api/chat/memories/" + item
        view = "/api/schedule?start=2027-03-10&end=2027-03-11"
        await api.put(path, json={"decision": "remember"})
        scenario = dict(
            week_start="2027-03-08",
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
        result = await api.post("/api/simulate?include_advice=false", json=scenario)
        assert result.json()["baseline"]["weekly_free_study_hours"] == 94.5

        async def plan(decision):
            run = h.start(AgentRequest(request_id=uuid4(), session_id=session, text="重排"))
            log = []
            async for frame in run.stream(0):
                event = json.loads(frame.split(b"data: ")[1])
                log.append(event)
                if event["type"] == "hitl_required":
                    card = event["payload"]
                    ticket = next(t for t in run.tickets if str(t) == card["task_id"])
                    h.decide(
                        ticket,
                        ApprovalDecision(run_id=run.id, revision=card["revision"], decision=decision),
                    )
            assert any(e["type"] == "hitl_required" for e in log), log
            return log[-1]

        assert (await plan("cancel"))["payload"]["status"] == "cancelled"
        assert [b["kind"] for b in (await api.get(view)).json()["blocks"]] == ["preference"]
        await plan("confirm")
        blocks = (await api.get(view)).json()["blocks"]
        assert next(b for b in blocks if b["kind"] == "task")["start"] == "2027-03-10T21:00:00+08:00"
        block = dict(
            id=str(uuid4()),
            title="实验",
            kind="class",
            start="2027-03-10T19:00:00+08:00",
            end="2027-03-10T20:00:00+08:00",
        )
        await api.put("/api/schedule/blocks/" + block["id"], json=block)
        assert (await api.get(view)).json()["conflicts"] == ["实验 与「训练」时间重叠"]
        await api.put(path, json={"decision": "undo"})
        assert (await api.get(view)).json()["conflicts"] == []
        # Move the task back into the freed hours. Overdue scheduling favours the least loaded day;
        # use an explicit deadline to exercise the normal planner's earliest available slot instead.
        from app.tools.energy_scheduler_engine import schedule_tasks
        from app.models.contracts import EnergyTask, ScheduleBlock

        future = EnergyTask(
            id=uuid4(),
            title="阅读",
            estimated_minutes=30,
            cognitive_load="low",
            deadline="2027-03-10T19:00:00+08:00",
        )
        actual = [ScheduleBlock.model_validate(b) for b in (await api.get(view)).json()["blocks"]]
        assert schedule_tasks([future], actual, [], 600, now)[0][0].start == now


@pytest.mark.anyio
async def test_ignored_fact_and_unquoted_candidate_never_become_saved(tmp_path):
    statement = "我刚拿了省赛二等奖"

    def facts(messages, info):
        items = [
            dict(kind="fact", title="省赛二等奖", evidence=statement),
            dict(kind="fact", title="校队队长", evidence="我是队长"),
        ]
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {"items": items})])

    async with client(tmp_path, fast=facts) as api:
        session = (await api.post("/api/chat/sessions")).json()["id"]
        events = await turn(api, session, statement)
        cards = [e["payload"]["memory"] for e in events if e["type"] == "memory_suggestion"]
        assert [c["title"] for c in cards] == ["省赛二等奖"]
        response = await api.put("/api/chat/memories/" + cards[0]["id"], json={"decision": "ignore"})
        assert response.json()["status"] == "ignored"
        assert (await api.get("/api/chat/memories")).json() == []


@pytest.mark.anyio
async def test_chat_can_read_calendar_and_assets_then_simulate_without_writes(tmp_path):
    async def tools(messages, _info):
        if any(isinstance(p, ToolReturnPart) for p in messages[-1].parts):
            yield "已比较这周的时间。"
        else:
            yield {
                0: DeltaToolCall(
                    name="query_schedule", json_args='{"start":"2027-03-08","end":"2027-03-15"}'
                ),
                1: DeltaToolCall(name="query_assets", json_args="{}"),
                2: DeltaToolCall(
                    name="simulate",
                    json_args=json.dumps(
                        {
                            "scenario": {
                                "week_start": "2027-03-08",
                                "additions": [
                                    dict(
                                        title="竞赛",
                                        weekly_contact_minutes=0,
                                        weekly_study_minutes=120,
                                        cognitive_load="low",
                                        duration_weeks=1,
                                    )
                                ],
                            }
                        }
                    ),
                ),
            }

    async with client(tmp_path, strong=tools) as api:
        await api.put(
            "/api/profile",
            json=dict(
                id=str(uuid4()),
                grade="大二",
                college="理学院",
                major="数学",
                goals=[],
                daily_energy_budget=600,
            ),
        )
        session = (await api.post("/api/chat/sessions")).json()["id"]
        view = "/api/schedule?start=2027-03-08&end=2027-03-15"
        before = (await api.get(view)).json()
        events = await turn(api, session, "查查课表和材料，再试算每周加两小时备赛。")
        assert {"query_assets", "query_schedule", "simulate"} <= {
            e["payload"]["tool"] for e in events if e["type"] == "tool_start"
        }
        assert events[-1]["payload"]["result"]["report"]["delta"]["weekly_free_study_hours"] == -2
        assert (await api.get(view)).json() == before
        saved = (await api.get("/api/chat/sessions/" + session)).json()["turns"][0]["result"]
        assert saved == events[-1]["payload"]["result"]


@pytest.mark.anyio
async def test_sleep_rule_spans_midnight_and_failed_extraction_preserves_reply(tmp_path):
    statement = "每周二晚上十一点前必须睡，早上七点起"

    def bedtime(messages, info):
        if statement not in str(messages[-1].parts):
            raise RuntimeError("offline extractor")
        candidate = dict(
            kind="unavailable",
            title="睡眠",
            evidence=statement,
            weekdays=[2],
            start_minute=1380,
            end_minute=420,
        )
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {"items": [candidate]})])

    async with client(tmp_path, fast=bedtime) as api:
        session = (await api.post("/api/chat/sessions")).json()["id"]
        events = await turn(api, session, statement)
        memory = next(e["payload"]["memory"] for e in events if e["type"] == "memory_suggestion")
        await api.put("/api/chat/memories/" + memory["id"], json={"decision": "remember"})
        wednesday = (await api.get("/api/schedule?start=2027-03-10&end=2027-03-11")).json()["blocks"]
        assert [(b["start"], b["end"]) for b in wednesday] == [
            ("2027-03-09T23:00:00+08:00", "2027-03-10T07:00:00+08:00")
        ]
        events = await turn(api, session, "你好")
        assert not any(e["type"] == "memory_suggestion" for e in events)
        convo = (await api.get("/api/chat/sessions/" + session)).json()["turns"]
        assert convo[-1]["assistant_text"] == "我在听。" and convo[-1]["status"] == "completed"
