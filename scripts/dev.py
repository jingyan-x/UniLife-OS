"""Run the local API and Vite together. Also usable directly from PowerShell."""
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parents[1]


def stop_child(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":
        # Windows venv/python.exe launches a second interpreter, and Vite starts esbuild.
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        process.terminate()


def main() -> int:
    frontend = ROOT / "frontend"
    vite = frontend / "node_modules" / "vite" / "bin" / "vite.js"
    node = shutil.which("node")
    if not node or not vite.is_file():
        print("Install Node and run npm --prefix frontend ci first.", file=sys.stderr)
        return 1

    def stop(_signum, _frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    if os.name == "nt":
        signal.signal(signal.SIGBREAK, stop)
    processes = []
    child_flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    frontend_env = os.environ.copy()
    if "UNILIFE_PORT" in frontend_env:
        if not frontend_env.get("VITE_API_ORIGIN"):
            frontend_env.setdefault("VITE_API_BASE_URL", "http://127.0.0.1:" + frontend_env["UNILIFE_PORT"])
    try:
        processes.append(subprocess.Popen(
            [sys.executable, str(ROOT / "backend" / "sidecar.py")], creationflags=child_flags,
        ))
        processes.append(subprocess.Popen([node, str(vite)], cwd=frontend, env=frontend_env, creationflags=child_flags))
        while True:
            for process in processes:
                code = process.poll()
                if code is not None:
                    return code or 1
            time.sleep(0.25)
    except KeyboardInterrupt:
        return 0
    finally:
        for process in reversed(processes):
            stop_child(process)
        for process in processes:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    raise SystemExit(main())
