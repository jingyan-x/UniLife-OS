"""Release gate. Build the executable first, then run pytest backend/packaging_tests."""

import json
import os
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from io import BytesIO
from urllib.parse import urlsplit
from uuid import uuid4
from zipfile import ZipFile

import httpx
import pytest


@pytest.fixture
def model_origin():
    """A local OpenAI-compatible provider across the executable's actual process boundary."""

    class Provider(BaseHTTPRequestHandler):
        def do_POST(self):
            req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            base = {"id": "chatcmpl-fixture", "created": 1, "model": req["model"]}
            if req.get("stream"):

                def chunk(delta, finish=None):
                    event = dict(
                        base,
                        object="chat.completion.chunk",
                        choices=[dict(index=0, delta=delta, finish_reason=finish)],
                    )
                    return "data: " + json.dumps(event) + "\n\n"

                text = (
                    chunk({"role": "assistant", "content": "收到。"})
                    + chunk({}, "stop")
                    + "data: [DONE]\n\n"
                )
                last = req["messages"][-1]
                if last["role"] == "user" and "大学物理改为低负荷" in str(last["content"]):
                    arguments = {"action": "revise_course_loads", "arguments": {
                        "changes": [{"by": "course", "match": "大学物理", "load": "low"}]}}
                    text = chunk({"role": "assistant", "tool_calls": [{
                        "index": 0, "id": "call_revise", "type": "function", "function": {
                            "name": "execute_workbench_action", "arguments": json.dumps(arguments)}}]})
                    text += chunk({}, "tool_calls") + "data: [DONE]\n\n"
                mime = "text/event-stream"
            else:
                message = {"role": "assistant", "content": "建议保留周末自习。"}
                finish = "stop"
                for tool in req.get("tools", []):
                    fn = tool["function"]
                    props = fn["parameters"].get("properties", {})
                    if "items" in props:
                        args = {
                            "items": [dict(kind="fact", title="省赛二等奖", evidence="我拿了省赛二等奖")]
                        }
                    elif "ratings" in props:
                        args = {"ratings": [{"ref": 1, "load": "high", "reason": "物理推导需要持续注意。"}]}
                    else:
                        continue
                    message = {
                        "role": "assistant",
                        "tool_calls": [{"id": "call_result", "type": "function",
                                        "function": {"name": fn["name"], "arguments": json.dumps(args)}}],
                    }
                    finish = "tool_calls"
                text = json.dumps(
                    dict(
                        base,
                        object="chat.completion",
                        choices=[dict(index=0, message=message, finish_reason=finish)],
                    )
                )
                mime = "application/json"
            encoded = text.encode()
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Provider) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/v1"
        finally:
            server.shutdown()
            thread.join()


@contextmanager
def running(executable: Path, cwd: Path, data: Path, origin=None):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = os.environ.copy()
    for name in ("VIRTUAL_ENV", "PYTHONPATH", "PYTHONHOME"):
        env.pop(name, None)
    env.update(
        UNILIFE_PORT=str(port),
        UNILIFE_DATA_DIR=str(data),
        FAST_MODEL="test",
        STRONG_MODEL="test",
        PATH=os.defpath if os.name != "nt" else str(Path(os.environ["SystemRoot"]) / "System32"),
    )
    log = cwd.parent / f"sidecar-{port}.log"
    if origin:
        env.update(
            FAST_MODEL="openai-chat:gpt-4o-mini",
            STRONG_MODEL="openai-chat:gpt-4o-mini",
            OPENAI_BASE_URL=origin,
            OPENAI_API_KEY="local-fixture",
            NO_PROXY="127.0.0.1,localhost",
        )
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    with log.open("wb") as output:
        child = subprocess.Popen(
            [str(executable)],
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            creationflags=flags,
        )
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=15) as api:
            deadline = time.monotonic() + 120
            while child.poll() is None and time.monotonic() < deadline:
                try:
                    response = api.get("/api/health", timeout=1)
                except httpx.TransportError:
                    time.sleep(0.15)
                    continue
                assert response.status_code == 200
                assert response.json() == {"service": "unilife", "status": "ok", "api_version": "1"}
                print(f"Frozen API returned 200 on {port}. Data directory: {data}")
                break
            else:
                raise AssertionError(
                    f"Sidecar failed to start (exit={child.poll()})\n"
                    + log.read_text(encoding="utf-8", errors="replace")[-5000:]
                )
            yield api
    finally:
        if child.poll() is None:
            # On Windows the one-file bootloader and its worker share a process group.
            try:
                child.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGTERM)
                child.wait(timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                if os.name == "nt":
                    subprocess.run(
                        ["taskkill", "/PID", str(child.pid), "/T", "/F"],
                        stdout=subprocess.DEVNULL,
                        check=True,
                    )
                else:
                    child.kill()
                child.wait(timeout=10)


def test_standalone_health_writes_restart_and_isolation(tmp_path, model_origin, monkeypatch):
    name = "unilife-backend.exe" if os.name == "nt" else "unilife-backend"
    built = Path(__file__).resolve().parents[1] / "dist" / name
    assert built.is_file(), "Build the sidecar with python backend/build_sidecar.py first"
    # Only the distributed file is copied. Both the install folder and the cwd start empty.
    install = tmp_path / "portable app"
    install.mkdir()
    executable = Path(shutil.copy2(built, install / name))
    cwd = tmp_path / "empty cwd"
    cwd.mkdir()
    data = tmp_path / "用户资料 A"
    # Stand in for the OS browser only. The exe opens its real single-use loopback bridge.
    helper = tmp_path / "test_browser.py"
    mailbox = tmp_path / "browser_launch"
    helper.write_text(
        "import sys\nfrom pathlib import Path\nPath(sys.argv[1]).write_text(sys.argv[2],encoding='utf8')\n",
        encoding="utf8",
    )
    monkeypatch.setenv(
        "BROWSER",
        f'"{Path(sys.executable).as_posix()}" "{helper.as_posix()}" "{mailbox.as_posix()}" "%s"',
    )
    profile = dict(
        id=str(uuid4()),
        grade="大一",
        college="验收学院",
        major="数学",
        goals=[],
        daily_energy_budget=300,
    )
    proof = b"Independent sidecar upload"
    with running(executable, cwd, data, model_origin) as api:
        assert "单份 PDF" in api.get("/api/campus/options").json()["templates"]
        entry = {
            "id": str(uuid4()),
            "change": {"kind": "money", "amount": 12.5, "title": "测试午餐", "category": "餐饮"},
        }
        assert api.post("/api/life", json=entry).status_code == 200
        assert api.get("/api/life").json()["finance"]["spent"] == 12.5
        assert api.get("/api/profile").status_code == 404
        assert api.put("/api/profile", json=profile).status_code == 200
        upload = api.post("/api/upload", files={"file": ("proof.txt", proof, "text/plain")})
        assert upload.status_code == 201
        file_id = upload.json()["file_id"]
        # Exercise lazy workflow imports and a model call inside the frozen process, with no API key.
        run = api.post(
            "/api/agent/stream", json={"request_id": str(uuid4()), "action": "reschedule_overdue_tasks"}
        )
        events = [json.loads(line[6:]) for line in run.text.splitlines() if line.startswith("data: ")]
        assert events[-1]["type"] == "done" and events[-1]["payload"]["status"] == "completed", events
        trial = api.post(
            "/api/simulate",
            json={
                "week_start": "2027-03-08",
                "additions": [
                    {
                        "title": "备赛",
                        "weekly_contact_minutes": 0,
                        "weekly_study_minutes": 150,
                        "duration_weeks": 1,
                        "cognitive_load": "medium",
                    }
                ],
            },
        )
        trial.raise_for_status()
        assert trial.json()["delta"]["weekly_free_study_hours"] == -2.5
        assert trial.json()["advice"], "The frozen model runtime did not produce advice"
        session = api.post("/api/chat/sessions").json()["id"]
        chat = api.post(
            "/api/agent/stream",
            json={"request_id": str(uuid4()), "session_id": session, "text": "我拿了省赛二等奖"},
        )
        log = [json.loads(line[6:]) for line in chat.text.splitlines() if line.startswith("data: ")]
        assert log[-1]["type"] == "done", log
        item = next(e["payload"]["memory"]["id"] for e in log if e["type"] == "memory_suggestion")
        assert api.put("/api/chat/memories/" + item, json={"decision": "remember"}).status_code == 200
        download = api.get("/api/schools/suat/extension.zip")
        download.raise_for_status()
        with ZipFile(BytesIO(download.content)) as extension:
            manifest = json.loads(extension.read("manifest.json"))
            assert manifest["manifest_version"] == 3
            for script in manifest["content_scripts"]:
                assert all(extension.read(file) for file in script["js"])
        route = "/api/schools/suat/timetable"
        job = api.post(route + "/auto", json={"resources": ["timetable", "exams", "grades"]})
        assert job.status_code == 202
        cutoff = time.monotonic() + 12
        while not mailbox.exists() and time.monotonic() < cutoff:
            time.sleep(0.1)
        address = urlsplit(mailbox.read_text(encoding="utf8"))
        mailbox.unlink()
        assert address.hostname == "127.0.0.1" and address.path == "/suat-connect"
        with httpx.Client(base_url=f"http://127.0.0.1:{address.port}", trust_env=False) as bridge:
            assert bridge.get(address.path).status_code == 200
            headers = {"Authorization": "Bearer " + address.fragment, "X-UniLife-Version": "1.4.1"}
            ready = bridge.post("/suat-ready", headers=headers)
            assert ready.status_code == 204 and ready.headers["X-UniLife-Mode"] == "auto"
            result = bridge.post(
                "/suat-result",
                headers={**headers, "Content-Type": "text/csv", "X-UniLife-Term-Start": "2027-03-08"},
                content="课程名称,星期,上课时间,周次\n大学物理,周一,10:00-12:00,1-2".encode(),
            )
            assert result.status_code == 204
            exam = bridge.post(
                "/suat-exams",
                headers=headers,
                json=[
                    {
                        "course": "示例考试",
                        "exam_type": "期末",
                        "day": "2027-05-13",
                        "start": "13:30",
                        "end": "15:00",
                        "location": "示例 A101",
                        "seat": "8",
                    }
                ],
            )
            assert exam.status_code == 204 and exam.headers["X-UniLife-Next"] == "grades"
            assert (
                bridge.post(
                    "/suat-grades",
                    headers=headers,
                    json=[
                        {
                            "course": "示例课程",
                            "term": "2026-2027-1",
                            "grade": "85",
                            "point": "3.5",
                            "credits": "2",
                        }
                    ],
                ).status_code
                == 204
            )
        cutoff = time.monotonic() + 8
        while time.monotonic() < cutoff:
            state = api.get(route).json()["job"]
            if state["state"] == "done":
                break
            time.sleep(0.1)
        assert state["state"] == "done" and state["changes"]["added"] == 2
        with api.stream("POST", "/api/agent/stream", json={
            "request_id": str(uuid4()), "action": "assess_course_load", "view_week": "2027-03-08",
        }) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if not line.startswith("data: "):
                    continue
                event = json.loads(line[6:])
                if event["type"] == "hitl_required":
                    card = event["payload"]
                    assert len(card["diff"]) == 1 and "物理推导" in card["diff"][0]["after"]
                    api.post("/api/agent/confirm/" + card["task_id"], json={
                        "run_id": card["run_id"], "revision": card["revision"], "decision": "confirm",
                    }).raise_for_status()
            assert event["type"] == "done" and event["payload"]["status"] == "completed"
        with api.stream("POST", "/api/agent/stream", json={
            "request_id": str(uuid4()), "session_id": session, "text": "大学物理改为低负荷",
            "workspace_view": "assets", "view_week": "2027-03-08",
        }) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if not line.startswith("data: "):
                    continue
                event = json.loads(line[6:])
                if event["type"] == "hitl_required":
                    card = event["payload"]
                    assert card["diff"] == [{"field": "大学物理", "before": "高负荷", "after": "低负荷"}]
                    api.post("/api/agent/confirm/" + card["task_id"], json={
                        "run_id": card["run_id"], "revision": card["revision"], "decision": "confirm",
                    }).raise_for_status()
            assert event["payload"]["result"]["kind"] == "course_load_update"

    database = data / "workbench.sqlite3"
    assert database.is_file()
    db = sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)
    try:
        (saved,) = db.execute("SELECT body FROM records WHERE kind='profile' AND id='me'").fetchone()
        assert json.loads(saved)["id"] == profile["id"]
    finally:
        db.close()
    assert (data / "uploads" / file_id).read_bytes() == proof
    with running(executable, cwd, data) as restarted:
        academic = restarted.get("/api/schools/suat/records").json()
        assert academic["exams"][0]["seat"] == "8" and academic["grades"][0]["grade"] == "85"
        assert any(
            row["kind"] == "transcript" and row["origin"] == "suat"
            for row in restarted.get("/api/assets").json()["items"]
        )
        assert restarted.get("/api/life").json()["finance"]["spent"] == 12.5
        assert restarted.get("/api/profile").json()["id"] == profile["id"]
        transcript = restarted.get("/api/chat/sessions/" + session).json()
        assert transcript["turns"][0]["assistant_text"] == "收到。"
        assert transcript["memories"][0]["status"] == "saved"
        week = restarted.get("/api/schedule?start=2027-03-08&end=2027-03-22").json()
        lessons = week["blocks"]
        assert [(b["title"], b["school"]) for b in lessons] == [("大学物理", "suat")] * 2
        assert all(b["cognitive_load"] == "low" and week["course_load_reasons"][b["course_id"]] for b in lessons)
        assert transcript["turns"][-1]["result"]["changes"][0]["after"] == "低负荷"
    with running(executable, cwd, tmp_path / "用户资料 B") as isolated:
        assert isolated.get("/api/profile").status_code == 404
        assert isolated.get("/api/chat/sessions").json() == []
        assert isolated.get("/api/schools/suat/timetable").json() == {"job": None, "last_term": None}
    assert list(install.iterdir()) == [executable]
    assert not list(cwd.iterdir())
