import asyncio
import json
from uuid import UUID, uuid4

import pytest
from app.agents.harness import Models, RequestError, UniLifeDeps
from app.main import create_app
from app.models.contracts import AgentRequest, ApprovalDecision, FieldChange
from httpx import ASGITransport, AsyncClient
from pydantic_ai import Agent, RunContext
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.models.test import TestModel


@pytest.mark.anyio
@pytest.mark.parametrize("decision", ["confirm", "cancel"])
async def test_paused_run_replays_without_reexecuting(tmp_path, decision):
    model = TestModel(call_tools=["read_balance"], custom_output_text="preview")
    agent = Agent(model, deps_type=UniLifeDeps, instructions="Read local state.")

    @agent.tool
    def read_balance(ctx: RunContext[UniLifeDeps]) -> int:
        return ctx.deps.store.snapshot()[0]

    async def flow(deps, request):
        await deps.step("preview", lambda: agent.run(request.text, deps=deps))
        rev, _ = deps.store.snapshot()
        await deps.approve("Save", [FieldChange(field="name", before=None, after="sample")], rev)
        deps.store.save([("sample", "one", {"value": 1})], expected=rev)
        return "saved"

    app = create_app(tmp_path, Models(model, model), flow)
    h = app.state.harness
    q = AgentRequest(request_id=uuid4(), text="prepare")
    run = h.start(q)
    received = []
    async for frame in run.stream(0):
        event = json.loads(frame.split(b"data: ")[1])
        received.append(event["type"])
        if event["type"] == "hitl_required":
            card = event["payload"]
            break
    assert received == ["plan", "tool_start", "tool_result", "hitl_required"]
    assert h.store.snapshot("sample")[1]["sample"] == [] and not run.worker.done()
    url = f"/api/agent/confirm/{card['task_id']}"
    body = {"run_id": card["run_id"], "revision": card["revision"], "decision": decision}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost") as client:
        assert (await client.post(url, json={**body, "revision": 99})).status_code == 409
        first = await client.post(url, json=body)
        assert first.status_code == 200
        assert (await client.post(url, json=body)).json() == first.json()
        opposite = "cancel" if decision == "confirm" else "confirm"
        assert (await client.post(url, json={**body, "decision": opposite})).status_code == 409
        await asyncio.wait_for(run.worker, 5)
        replay = await client.post(
            "/api/agent/stream", json=q.model_dump(mode="json"), headers={"Last-Event-ID": "4"}
        )
        assert replay.status_code == 200 and "text/event-stream" in replay.headers["content-type"]
        events = [json.loads(line[6:]) for line in replay.text.splitlines() if line.startswith("data: ")]
        assert events[-1]["type"] == "done"
        assert events[-1]["payload"]["status"] == ("completed" if decision == "confirm" else "cancelled")
    assert len(h.store.snapshot("sample")[1]["sample"]) == int(decision == "confirm")
    with pytest.raises(RequestError) as changed:
        h.start(q.model_copy(update={"text": "different"}))
    assert changed.value.status == 409
    restored = create_app(tmp_path, Models(model, model), flow).state.harness
    assert restored.decide(UUID(card["task_id"]), ApprovalDecision(**body)).decision == decision
    with pytest.raises(RequestError) as expired:
        restored.start(q)
    assert expired.value.status == 410


def test_output_spill_is_scoped_to_run(tmp_path):
    deps = create_app(tmp_path).state.harness
    run_id = uuid4()
    text = "课程" * 2000
    ref = deps.store.compact(text, run_id)
    assert len(ref["preview"]) < len(text) and ref["characters"] == len(text)
    assert (tmp_path / ref["path"]).read_text(encoding="utf-8") == text
    assert UUID(ref["artifact_id"])


@pytest.mark.anyio
async def test_function_model_can_read_oversized_output_in_its_own_run(tmp_path):
    def respond(messages, info):
        last_parts = messages[-1].parts
        if isinstance(last_parts[0], ToolReturnPart):
            assert last_parts[0].content == "END"
            return ModelResponse(parts=[TextPart("read END")])
        ref = json.loads(last_parts[-1].content)
        assert ref["characters"] == 2503 and "END" not in ref["preview"]
        return ModelResponse(
            parts=[ToolCallPart("read_output", {"artifact_id": ref["artifact_id"], "offset": 2500})]
        )

    model = FunctionModel(respond)

    async def flow(deps, request):
        return await deps.infer(
            model, str, "Read the last three characters.", deps.evidence("x" * 2500 + "END")
        )

    h = create_app(tmp_path, Models(model, model), flow).state.harness
    run = h.start(AgentRequest(request_id=uuid4(), text="read"))
    await run.worker
    assert any(json.loads(data)["payload"].get("text") == "read END" for _, data in run.events)


@pytest.mark.anyio
@pytest.mark.parametrize("mode", ["expire", "stale"])
async def test_expired_or_stale_approval_does_not_write(tmp_path, mode):
    model = TestModel(call_tools=[])

    async def flow(deps, request):
        await deps.approve("保存", [FieldChange(field="x", before=None, after="y")], 0)
        deps.store.save([("sample", "one", {"value": 1})], expected=0)
        return "done"

    h = create_app(
        tmp_path, Models(model, model), flow, approval_timeout=0.04 if mode == "expire" else 3
    ).state.harness
    run = h.start(AgentRequest(request_id=uuid4(), text="save"))
    async for frame in run.stream(0):
        payload = json.loads(frame.split(b"data: ")[1])
        if payload["type"] == "hitl_required":
            break
    card = payload["payload"]
    if mode == "expire":
        await run.worker
    else:
        h.store.save([("other", "id", {"changed": True})])
    with pytest.raises(RequestError) as rejected:
        h.decide(
            UUID(card["task_id"]),
            ApprovalDecision(run_id=run.id, revision=card["revision"], decision="confirm"),
        )
    assert rejected.value.status == (410 if mode == "expire" else 409)
    await run.worker
    assert not h.store.snapshot("sample")[1]["sample"]
    assert json.loads(run.events[-1][1])["type"] == "error"
