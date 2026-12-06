import json
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from uuid import uuid4

import pytest
from app.main import create_app
from app.tools import student_life
from httpx import ASGITransport, AsyncClient


def public_api(root):
    return AsyncClient(transport=ASGITransport(app=create_app(root)), base_url="http://localhost")


@pytest.mark.anyio
async def test_existing_personal_ledger_is_imported_once_and_does_not_copy_chat(tmp_path, monkeypatch):
    monkeypatch.setattr(student_life, "ROOT", tmp_path)
    root = tmp_path / "data"
    root.mkdir()
    old = root / "user_data.json"
    today = date.today().isoformat()
    old.write_text(
        json.dumps(
            {
                "extra_transactions": [{"date": today, "amount": 8, "item": "早餐", "category": "餐饮"}],
                "extra_todos": [{"id": 8, "task": "借阅", "deadline": today, "done": False}],
                "chat_messages": [{"text": "not migrated"}],
            }
        ),
        encoding="utf8",
    )
    original = old.read_bytes()
    for _ in range(2):
        async with public_api(root / "workbench") as api:
            result = (await api.get("/api/life")).json()
            assert result["finance"]["spent"] == 8 and len(result["todos"]) == 1
            assert (await api.get("/api/chat/sessions")).json() == []
    assert old.read_bytes() == original


@pytest.mark.anyio
async def test_daily_records_reopen_and_duplicate_retry_only_writes_once(tmp_path):
    today = date.today().isoformat()
    async with public_api(tmp_path) as client:

        async def save(**fields):
            body = {"id": str(uuid4()), "change": fields}
            for _ in range(2):
                res = await client.post("/api/life", json=body)
                assert res.status_code == 200, res.text

        await save(kind="money", title="午餐", category="餐饮", amount=18.5)
        await save(kind="budget", amount=500, month=today)
        await save(kind="daily", day=today, steps=6000, sleep=7.5, mood="开心")
        await save(kind="water")
        await save(kind="workout", sport="跑步", minutes=25)
        await save(kind="todo", title="借书", deadline=today)
        await save(kind="trip", destination="城市步行", dates="周末", packing_list=["水杯"])
        await save(kind="stop", time="10:00", activity="参观", location="博物馆")
        await save(kind="pack", item="水杯", checked=True)
    async with public_api(tmp_path) as client:
        data = (await client.get("/api/life")).json()
        assert data["finance"]["spent"] == 18.5 and data["finance"]["remaining"] == 481.5
        assert data["health"]["today_steps"] == 6000 and data["health"]["sleep_hours"] == 7.5
        assert data["health"]["water_cups"] == 1 and data["health"]["mood"] == "开心"
        assert data["health"]["week_minutes"] == 25 and data["todos"][0]["task"] == "借书"
        schedule = (
            await client.get(
                "/api/schedule",
                params={
                    "start": today,
                    "end": (date.fromisoformat(today) + timedelta(days=1)).isoformat(),
                },
            )
        ).json()
        assert any(t["title"] == "借书" and t["id"] == data["todos"][0]["id"] for t in schedule["tasks"])
        assert data["travel"]["trip_name"] == "城市步行" and data["packing_checked"] == ["水杯"]
        assert [s["location"] for s in data["travel"]["itinerary"]] == ["博物馆"]


@pytest.mark.anyio
async def test_shared_campus_calculations_and_preflight(tmp_path):
    async with public_api(tmp_path) as client:
        d = date.today() + timedelta(days=1)
        starts = [f"{d} 14:00", f"{d} 16:00"]
        poll = (
            await client.post(
                "/api/campus/invite", json={"title": "组会", "minutes": 30, "starts": starts}
            )
        ).json()
        assert len(poll["slots"]) == 2
        reply = (
            await client.post(
                "/api/campus/replies",
                json={"invitation": poll["invitation"], "participant": "a", "votes": ["可来", "不能来"]},
            )
        ).json()["reply"]
        count = (
            await client.post(
                "/api/campus/replies", json={"invitation": poll["invitation"], "replies": [reply, reply]}
            )
        ).json()
        assert count["participants"] == 1 and count["votes"] == [[1, 0, 0], [0, 0, 1]]
        result = await client.post(
            "/api/campus/arrival",
            json={
                "campus": "深理工 · 光明主校区",
                "span": "同一片区",
                "speed": 75,
                "activity": 5,
                "buffer": 2,
                "start": f"{d}T12:00",
                "deadline": f"{d}T13:00",
            },
        )
        assert result.json()["status"] == "按估算赶得上"
        rules = (await client.get("/api/campus/options")).json()["templates"]["单份 PDF"]
        report = await client.post(
            "/api/campus/preflight",
            data={"rules": json.dumps(rules)},
            files={"main": ("report.txt", b"demo", "text/plain")},
        )
        assert report.status_code == 200 and any(r["status"] == "需修改" for r in report.json())
        cfg = {"base_url": "http://127.0.0.1:12345/v1", "fast": "x", "strong": "y", "key": "mock-secret"}
        settings = await client.put("/api/model-settings", json=cfg)
        assert settings.status_code == 200 and "mock-secret" not in settings.text
        assert (await client.post("/api/model-settings/reset")).json() == {}


@pytest.mark.anyio
async def test_native_model_protocols_fetch_local_catalog_and_keep_keys_out_of_state(tmp_path):
    seen = []

    class Catalog(BaseHTTPRequestHandler):
        def do_GET(self):
            native = self.headers.get("x-api-key") == "fixture-key"
            seen.append((self.path, native, self.headers.get("Authorization") == "Bearer fixture-key"))
            item = (
                {
                    "id": "fixture-model",
                    "type": "model",
                    "display_name": "Fixture",
                    "created_at": "2026-01-01T00:00:00Z",
                }
                if native
                else {"id": "fixture-model", "object": "model", "created": 1, "owned_by": "test"}
            )
            raw = json.dumps(
                {
                    "data": [item],
                    "object": "list",
                    "has_more": False,
                    "first_id": "fixture-model",
                    "last_id": "fixture-model",
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Catalog) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            async with public_api(tmp_path) as api:
                for protocol in ("openai", "anthropic"):
                    body = {
                        "protocol": protocol,
                        "base_url": f"http://127.0.0.1:{server.server_port}/v1",
                        "key": "fixture-key",
                    }
                    catalog = await api.post("/api/model-settings/catalog", json=body)
                    assert catalog.json() == ["fixture-model"], catalog.text
                    assert (
                        await api.put(
                            "/api/model-settings",
                            json={**body, "fast": "fixture-model", "strong": "fixture-model"},
                        )
                    ).status_code == 200
                    saved = (await api.get("/api/model-settings")).json()
                    assert saved["protocol"] == protocol and "key" not in saved
            assert seen == [("/v1/models", False, True), ("/v1/models", True, False)]
        finally:
            server.shutdown()
            thread.join()
