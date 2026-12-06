"""Release gate. Build the executable first, then run pytest backend/packaging_tests."""

import json
import os
import shutil
import signal
import socket
import sqlite3
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import httpx


@contextmanager
def running(executable: Path, cwd: Path, data: Path):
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


def test_standalone_health_writes_restart_and_isolation(tmp_path):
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
    profile = dict(
        id=str(uuid4()),
        grade="大一",
        college="验收学院",
        major="数学",
        goals=[],
        daily_energy_budget=300,
    )
    proof = b"Independent sidecar upload"
    with running(executable, cwd, data) as api:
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
        assert restarted.get("/api/profile").json()["id"] == profile["id"]
    with running(executable, cwd, tmp_path / "用户资料 B") as isolated:
        assert isolated.get("/api/profile").status_code == 404
    assert list(install.iterdir()) == [executable]
    assert not list(cwd.iterdir())
