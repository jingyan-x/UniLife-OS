from datetime import date
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.client import HTTPConnection
import os
from pathlib import Path
from queue import Queue
from threading import Event, Thread
from urllib.parse import urlsplit
import webbrowser

import pytest
from playwright.sync_api import Error, sync_playwright

from modules.persistence import import_courses
from modules.schedule import get_schedule
from modules.schedule_import import parse_timetable
from modules.schedule_import import SUAT_TIMETABLE
from modules.suat_browser_bridge import read_from_default_browser
from modules.suat_sync import read_school_timetable


def test_school_browser_waits_for_login_and_imports_personal_rows(tmp_data_file):
    course_route = "/student/for-std/course-table"
    requests = []

    def timetable(course, detail=""):
        return ("<meta charset='utf-8'><table><thead><tr><th>课程名称</th><th>星期</th>"
                "<th>上课时间</th><th>地点</th></tr></thead><tbody>"
                f"<tr><td>{course}</td><td>周一</td><td>08:30-10:00</td><td>主校区</td></tr>"
                f"</tbody></table>{detail}").encode()

    class School(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append(self.path)
            if self.path == "/login":
                self.send_response(200)
                body = timetable("登录前的表格", "<script>setTimeout(() => location.href='/signed-in', 600)</script>")
            elif self.path == "/signed-in":
                self.send_response(302)
                self.send_header("Set-Cookie", "school_fixture=signed-in; Path=/; HttpOnly")
                self.send_header("Location", course_route + "/selected-term")
                body = b""
            elif self.path.startswith(course_route):
                if self.headers.get("Cookie") == "school_fixture=signed-in":
                    self.send_response(200)
                    view_switch = ("<meta charset='utf-8'><style>table{display:none}</style>"
                                   "<button onclick=\"document.querySelector('table').style.display='table'\">列表模式</button>")
                    body = view_switch.encode() + timetable("登录后个人课表")
                else:
                    self.send_response(302)
                    self.send_header("Location", "/login")
                    body = b""
            else:
                self.send_error(404)
                return
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), School) as server, sync_playwright() as playwright:
        browser = None
        for channel in ("msedge", "chrome", None):
            try:
                browser = playwright.chromium.launch(channel=channel, headless=True)
                break
            except Error:
                continue
        if browser is None:
            pytest.skip("Chromium, Chrome or Edge is needed for the local browser integration test")
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            visited = Event()
            url = f"http://127.0.0.1:{server.server_port}{course_route}"
            payload = read_school_timetable(browser, url, Event(), visited, timeout=10)
        finally:
            browser.close()
            server.shutdown()
            thread.join()

    rows = parse_timetable("suat-timetable.csv", payload)
    assert visited.is_set()
    assert requests.index("/login") < requests.index(course_route + "/selected-term")
    assert import_courses(rows, source="深圳理工大学教务") == 1
    assert import_courses(rows, source="深圳理工大学教务") == 0
    assert [course["course"] for course in get_schedule(date(2026, 11, 23))] == ["登录后个人课表"]


def test_default_browser_bridge_merges_one_authorized_timetable(tmp_data_file, monkeypatch):
    opened: Queue[str] = Queue()
    cancelled, connected = Event(), Event()

    def open_browser(url, *, new):
        assert new == 2
        opened.put(url)
        return True

    monkeypatch.setattr(webbrowser, "open", open_browser)
    with ThreadPoolExecutor() as executor:
        job = executor.submit(read_from_default_browser, cancelled, connected, timeout=10)
        try:
            address = urlsplit(opened.get(timeout=3))
            assert address.hostname == "127.0.0.1" and address.path == "/suat-connect"
            assert len(address.fragment) == 64
            client = HTTPConnection(address.hostname, address.port, timeout=3)
            client.request("GET", address.path)
            response = client.getresponse()
            landing = response.read()
            assert response.status == 200 and b"data-unilife-suat-bridge" in landing
            assert address.fragment.encode() not in landing

            def post(path, token, content=b""):
                client.request("POST", path, content, {
                    "Authorization": f"Bearer {token}", "Content-Type": "text/csv; charset=utf-8",
                })
                response = client.getresponse()
                response.read()
                return response.status

            timetable = "课程名称,星期,上课时间,地点\n默认浏览器导入,周一,08:30-10:00,主校区\n".encode()
            assert post("/suat-result", "wrong-token", timetable) == 403
            assert not job.done()
            assert post("/suat-ready", address.fragment) == 204
            assert connected.wait(1)
            assert post("/suat-result", address.fragment, timetable) == 204
            rows = parse_timetable("school.csv", job.result(timeout=3))
            assert import_courses(rows, source="深圳理工大学教务") == 1
            assert [course["course"] for course in get_schedule(date(2026, 11, 23))] == ["默认浏览器导入"]
            client.close()
        finally:
            cancelled.set()


def test_default_browser_extension_reuses_login_and_waits_for_confirmation(tmp_data_file, tmp_path, monkeypatch):
    opened: Queue[str] = Queue()
    cancelled, connected = Event(), Event()

    def capture_open(url, *, new):
        opened.put(url)
        return True

    monkeypatch.setattr(webbrowser, "open", capture_open)
    extension = Path(__file__).resolve().parents[1] / "integrations" / "suat"
    observed = []

    def serve_school(route):
        if route.request.url == SUAT_TIMETABLE:
            signed_in = ("school_fixture=existing-login" in route.request.all_headers().get("cookie", ""))
            observed.append(signed_in)
            if signed_in:
                route.fulfill(content_type="text/html; charset=utf-8", body=(
                    "<meta charset='utf-8'><table><tr><th>课程名称</th><th>星期</th><th>上课时间</th></tr>"
                    "<tr><td>已登录课表</td><td>周一</td><td>08:30-10:00</td></tr></table>"
                ))
                return
        route.fulfill(status=401, body="The school would require login here.")

    with sync_playwright() as playwright, ThreadPoolExecutor() as executor:
        binary = os.getenv("UNILIFE_TEST_CHROMIUM_EXECUTABLE") or playwright.chromium.executable_path
        if not Path(binary).is_file():
            pytest.skip("Install Playwright Chromium to test the unpacked browser extension")
        context = playwright.chromium.launch_persistent_context(
            tmp_path / "browser-profile", executable_path=binary, channel="chromium", headless=True,
            args=[f"--disable-extensions-except={extension}", f"--load-extension={extension}"],
        )
        job = executor.submit(read_from_default_browser, cancelled, connected, timeout=15)
        try:
            context.route("https://jw.suat-sz.edu.cn/**", serve_school)
            context.add_cookies([{"name": "school_fixture", "value": "existing-login", "url": SUAT_TIMETABLE}])
            page = context.new_page()
            page.goto(opened.get(timeout=3), wait_until="commit")
            confirm = page.get_by_role("button", name="同步到 UniLife", exact=True)
            confirm.wait_for(timeout=8000)
            assert connected.is_set() and observed == [True]
            confirm.evaluate("button => button.click()")
            assert not job.done()
            confirm.click()
            courses = parse_timetable("school.csv", job.result(timeout=4))
            assert [course["course"] for course in courses] == ["已登录课表"]
        finally:
            cancelled.set()
            context.close()
