"""Run the native, triple-suffixed artifact using the desktop shell's pipe protocol."""

import os
from pathlib import Path
import queue
import signal
import socket
import subprocess
import threading

import httpx

from build_sidecar import native_target


def test_staged_sidecar_binds_its_own_port_and_stops_on_eof(tmp_path):
    name = f"unilife-backend-{native_target()}" + (".exe" if os.name == "nt" else "")
    binary = Path(__file__).resolve().parents[2] / "src-tauri" / "binaries" / name
    with socket.socket() as occupied:
        occupied.bind(("127.0.0.1", 0))
        occupied.listen()
        requested = occupied.getsockname()[1]
        env = {
            **os.environ,
            "UNILIFE_DESKTOP": "1",
            "UNILIFE_PORT": str(requested),
            "UNILIFE_DATA_DIR": str(tmp_path / "desktop data"),
        }
        child = subprocess.Popen(
            [str(binary)],
            env=env,
            cwd=tmp_path,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=None,
            start_new_session=os.name != "nt",
        )
        try:
            ready = queue.Queue()

            def read_stdout():
                for line in child.stdout:
                    if line.startswith(b"UNILIFE_READY "):
                        ready.put(int(line.split()[1]))
                        break
                else:
                    ready.put(None)

            threading.Thread(target=read_stdout, daemon=True).start()
            port = ready.get(timeout=120)
            assert port and port != requested
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False) as api:
                for origin in ("http://tauri.localhost", "tauri://localhost"):
                    response = api.get("/api/health", headers={"Origin": origin})
                    assert response.json()["status"] == "ok"
                    assert response.headers["access-control-allow-origin"] == origin
                    assert (
                        api.post("/api/agent/stream", json={}, headers={"Origin": origin}).status_code
                        == 422
                    )
                assert (
                    api.post(
                        "/api/agent/stream", json={}, headers={"Origin": "https://example.org"}
                    ).status_code
                    == 403
                )
            child.stdin.close()
            assert child.wait(timeout=20) == 0
            with socket.socket() as probe:
                assert probe.connect_ex(("127.0.0.1", port)) != 0
        finally:
            if child.poll() is None:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/T", "/F", "/PID", str(child.pid)], check=False)
                else:
                    os.killpg(child.pid, signal.SIGKILL)
                child.wait(timeout=10)
            child.stdout.close()
            child.stdin.close()
