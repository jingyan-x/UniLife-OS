"""Exercise live HTTP streaming while a separate HTTP request resolves the approval."""

import asyncio
import json
import socket
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
import uvicorn
from app.agents.harness import Models
from app.main import create_app
from httpx import AsyncClient
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.models.test import TestModel


@pytest.mark.anyio
async def test_live_schedule_stream_resumes_once_and_replays(tmp_path):
    deadline = datetime.now(timezone.utc) + timedelta(days=4)
    task_id = uuid4()

    def route(messages, info):
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {"engine": "schedule"})])

    workload = {
        "new_tasks": [
            {
                "id": str(task_id),
                "title": "实验报告",
                "deadline": deadline.isoformat(),
                "estimated_minutes": 90,
                "cognitive_load": "high",
                "vague": True,
                "micro_starter": {"action": "打开报告模板并写下实验目的", "minutes": 10},
            }
        ],
        "existing_ids": [],
    }
    app = create_app(
        tmp_path, Models(FunctionModel(route), TestModel(call_tools=[], custom_output_args=workload))
    )
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen()
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", lifespan="on"))
    serving = asyncio.create_task(server.serve(sockets=[sock]))
    try:
        async with AsyncClient(
            base_url=f"http://127.0.0.1:{sock.getsockname()[1]}", timeout=10, trust_env=False
        ) as client:

            async def ready():
                while not server.started:
                    await asyncio.sleep(0.01)

            await asyncio.wait_for(ready(), 5)
            assert (
                await client.put(
                    "/api/profile",
                    json={
                        "id": str(uuid4()),
                        "grade": "大一",
                        "college": "工学院",
                        "major": "CS",
                        "goals": [],
                        "daily_energy_budget": 180,
                    },
                )
            ).status_code == 200
            request = {"request_id": str(uuid4()), "text": "安排实验报告"}
            async with client.stream("POST", "/api/agent/stream", json=request) as response:
                assert response.status_code == 200
                cursor = 0
                async for line in response.aiter_lines():
                    if line.startswith("id: "):
                        cursor = int(line[4:])
                    if line.startswith("data: "):
                        event = json.loads(line[6:])
                        if event["type"] == "hitl_required":
                            card = event["payload"]
                            assert card["permission"] == "WRITE_CRITICAL"
                            assert app.state.harness.store.snapshot("task", "block")[1] == {
                                "task": [],
                                "block": [],
                            }
                            break
                        assert event["type"] not in ("error", "done"), event
            # The tab disconnected; the worker is still paused, and the cursor resumes this run.
            approve = {"run_id": card["run_id"], "decision": "confirm", "revision": card["revision"]}
            path = "/api/agent/confirm/" + card["task_id"]
            assert (await client.post(path, json=approve)).status_code == 200
            replay = await client.post(
                "/api/agent/stream", json=request, headers={"Last-Event-ID": str(cursor)}
            )
            events = [
                json.loads(line[6:]) for line in replay.text.splitlines() if line.startswith("data: ")
            ]
            assert events[-1]["type"] == "done" and events[-1]["payload"]["status"] == "completed"
            assert not any(e["type"] == "hitl_required" for e in events)
            assert (await client.post(path, json=approve)).status_code == 200
            view = (
                await client.get(
                    "/api/schedule",
                    params={
                        "start": str((deadline - timedelta(days=5)).date()),
                        "end": str((deadline + timedelta(days=2)).date()),
                    },
                )
            ).json()
            assert len(view["tasks"]) == 1 and view["tasks"][0]["micro_starter"]["minutes"] == 10
            assert (
                sum(
                    (datetime.fromisoformat(b["end"]) - datetime.fromisoformat(b["start"])).total_seconds()
                    / 60
                    for b in view["blocks"]
                )
                == 90
            )
    finally:
        server.should_exit = True
        await asyncio.wait_for(serving, 5)
        sock.close()
