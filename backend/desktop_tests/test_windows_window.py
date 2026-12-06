"""Windows release gate: a real embedded WebView2 and its own frozen backend."""

import json
import os
from pathlib import Path
import socket
import subprocess
import time
from urllib.error import URLError
from urllib.request import build_opener, ProxyHandler

import pytest
from playwright.sync_api import expect, sync_playwright

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Exercises the Windows window and Job Object")


def powershell(script):
    return subprocess.check_output(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        text=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ).strip()


def backend_pids(parent):
    return json.loads(
        powershell(f"""
        $all = @(Get-CimInstance Win32_Process -Property ProcessId,ParentProcessId,Name)
        $owned = @({parent})
        do {{
            $next = @($all | Where-Object {{ $_.ParentProcessId -in $owned -and $_.ProcessId -notin $owned }})
            $owned += @($next | ForEach-Object {{ $_.ProcessId }})
        }} while ($next.Count)
        ConvertTo-Json -Compress -InputObject @($all | Where-Object {{
            $_.ProcessId -in $owned -and $_.Name -in 'unilife-backend.exe','python.exe','pythonw.exe'
        }} | ForEach-Object {{ $_.ProcessId }})
    """)
    )


@pytest.mark.parametrize("shutdown", ["window", "host-terminated"])
def test_embedded_workbench_stops_its_process_tree(tmp_path, shutdown):
    default_app = Path(__file__).resolve().parents[2] / "src-tauri/target/debug/unilife-os.exe"
    app = Path(os.getenv("UNILIFE_TEST_DESKTOP_EXE", default_app)).resolve()
    assert app.is_file(), "Build with npm --prefix frontend run desktop -- build --debug --no-bundle"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        debug_port = sock.getsockname()[1]
    debug = f"http://127.0.0.1:{debug_port}"
    env = {
        **os.environ,
        "WEBVIEW2_USER_DATA_FOLDER": str(tmp_path / "webview"),
        "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": f"--remote-debugging-port={debug_port}",
        "TEMP": str(tmp_path),
        "TMP": str(tmp_path),
        "UNILIFE_PORT": "1",
        "UNILIFE_DATA_DIR": str(tmp_path / "wrong-root"),
    }
    proc = subprocess.Popen([str(app)], cwd=tmp_path, env=env, stdin=subprocess.DEVNULL)
    try:
        opener = build_opener(ProxyHandler({}))
        until = time.monotonic() + 90
        while time.monotonic() < until and proc.poll() is None:
            try:
                with opener.open(debug + "/json/list", timeout=1) as res:
                    if any("tauri.localhost" in p.get("url", "") for p in json.load(res)):
                        break
            except (OSError, URLError):
                pass
            time.sleep(0.15)
        else:
            pytest.fail(f"Desktop WebView did not load (exit={proc.poll()})")
        with sync_playwright() as playwright:
            browser = playwright.chromium.connect_over_cdp(debug)
            page = next(p for c in browser.contexts for p in c.pages if "tauri.localhost" in p.url)
            expect(page.get_by_text("后端已连接", exact=True)).to_be_visible(timeout=120000)
            url = page.evaluate("window.__TAURI_INTERNALS__.invoke('get_backend_url')")
            with page.expect_response(lambda r: r.url == url + "/api/health") as health:
                page.get_by_role("button", name="重新检测").click()
            assert health.value.json() == {"status": "ok", "service": "unilife", "api_version": "1"}
            assert health.value.header_value("access-control-allow-origin") == page.evaluate(
                "location.origin"
            )
            pids = backend_pids(proc.pid)
            assert len(pids) >= 2, f"Expected bootloader and worker; found {pids}"
            assert (Path(os.environ["APPDATA"]) / "com.unilife.os/workbench.sqlite3").is_file()
            assert not (tmp_path / "wrong-root").exists()
            if shutdown == "window":
                result = powershell(
                    f"$p=Get-Process -Id {proc.pid}; "
                    "if($p.MainWindowTitle -ne 'UniLife-OS'){throw 'Unexpected window'}; "
                    "$p.CloseMainWindow()"
                )
                assert result == "True"
            else:
                proc.kill()  # Deliberately kill only the shell. Windows must clean up its job.
            proc.wait(timeout=25)
        assert (
            powershell(
                f"@(Get-Process -Id {','.join(map(str, pids))} -ErrorAction SilentlyContinue).Count"
            )
            == "0"
        )
        with socket.socket() as check:
            assert check.connect_ex(("127.0.0.1", int(url.rsplit(":", 1)[1]))) != 0
        print(f"{shutdown}: {url}, {len(pids)} sidecar processes exited")
    finally:
        if proc.poll() is None:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], check=False)
            proc.wait(timeout=10)
