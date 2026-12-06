"""Start UniLife locally or verify its isolated, offline regression baseline."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
WORKSPACE_TABS = ["AI 对话", "数据看板", "财务账本", "运动训练", "机会日历"]


def serve(*, demo: bool) -> int:
    env = os.environ.copy()
    if demo:
        env["APP_MODE"] = "demo"
    return subprocess.call([
        sys.executable, "-m", "streamlit", "run", str(ROOT / "app.py"),
        "--server.address=127.0.0.1", "--server.headless=true",
    ], cwd=ROOT, env=env)


def verify() -> int:
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    os.environ.update(
        APP_MODE="personal", PYTHON_DOTENV_DISABLED="1", PYTEST_ADDOPTS="",
        DEEPSEEK_API_KEY="", DOUBAO_API_KEY="", TAVILY_API_KEY="",
    )

    import pytest
    from modules import persistence

    class StartupSmoke:
        def pytest_sessionstart(self, session):
            from streamlit.testing.v1 import AppTest

            app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
            tabs = [tab.label for tab in app.tabs]
            if app.exception or any(tab not in tabs for tab in WORKSPACE_TABS):
                pytest.exit(f"App smoke failed. Tabs: {tabs!r}. Exceptions: {app.exception!r}", returncode=1)
            print(f"App smoke passed ({len(WORKSPACE_TABS)} workspace tabs, isolated data).", flush=True)

    with TemporaryDirectory(prefix="unilife-baseline-") as directory:
        isolated = Path(directory)
        persistence.DATA_DIR = isolated / "data"
        persistence.DATA_FILE = persistence.DATA_DIR / "user_data.json"

        return int(pytest.main([
            "--basetemp", str(isolated / "pytest"), "-p", "no:cacheprovider",
            "-o", "addopts=-ra --strict-markers", "-o", "faulthandler_timeout=30",
        ], plugins=[StartupSmoke()]))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true", help="Run the app on loopback instead of verifying it.")
    parser.add_argument("--demo", action="store_true", help="Use demo data with --serve.")
    args = parser.parse_args()
    if args.demo and not args.serve:
        parser.error("--demo requires --serve")
    return serve(demo=args.demo) if args.serve else verify()


if __name__ == "__main__":
    raise SystemExit(main())
