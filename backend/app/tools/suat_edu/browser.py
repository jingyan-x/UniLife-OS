"""Receive one user-confirmed timetable from the normal browser's extension."""

from concurrent.futures import Future
from dataclasses import dataclass
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import secrets
import json
import re
import socket
from threading import Event, Lock
from time import monotonic
import webbrowser

from .tables import MAX_BYTES


class BrowserConnection(Event):
    version: str | None = None


_CONNECT_PAGE = """<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>连接 UniLife 教务同步</title>
<body data-unilife-suat-bridge style="max-width:40rem;margin:10vh auto;padding:0 1.5rem;font:1rem/1.7 system-ui,sans-serif">
<h1>用默认浏览器同步教务</h1>
<p>UniLife 将在此浏览器打开深理工个人课表。到课表页后，点击「同步到 UniLife」。</p>
<p id="unilife-bridge-status">等待课表扩展连接。如果还没安装扩展，请在 Edge 或 Chrome 的扩展管理页加载项目中的 <code>integrations/suat</code> 文件夹，再刷新本页。首次使用可从工作台下载扩展并解压加载。</p>
</body></html>""".encode("utf-8")


@dataclass(frozen=True)
class BrowserTable:
    csv: bytes
    first_monday: str | None
    exams: tuple = ()
    grades: tuple = ()
    skipped: tuple = ()


def read_from_default_browser(cancelled: Event, course_page_open: Event, *, timeout: float) -> bytes:
    return receive_table(cancelled, course_page_open, timeout=timeout).csv


def receive_table(
    cancelled: Event,
    course_page_open: Event,
    *,
    timeout: float,
    automatic=False,
    resources=("timetable",),
) -> BrowserTable:
    token = secrets.token_hex(32)
    result: Future[BrowserTable] = Future()
    pending = list(resources)
    parts = {}
    skipped = []
    first_monday = None
    landing = _CONNECT_PAGE
    if automatic:
        entry = (
            "https://jw.suat-sz.edu.cn/"
            + "student/for-std/"
            + {"timetable": "course-table", "exams": "exam-arrange", "grades": "grade/sheet"}[pending[0]]
        )
        landing = landing.replace(
            b"<title>", f'<meta http-equiv="refresh" content="3;url={entry}"><title>'.encode()
        )
        if pending[0] != "timetable":
            landing = landing.replace(
                b"data-unilife-suat-bridge ",
                f'data-unilife-suat-bridge data-academic-portal="{pending[0]}" '.encode(),
            )
    write_lock = Lock()

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(6)

        def log_message(self, *_args):
            pass

        def do_GET(self):
            if self.headers.get("Host") != host or self.path != "/suat-connect":
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(landing)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'")
            self.end_headers()
            self.wfile.write(landing)

        def do_POST(self):
            nonlocal first_monday
            paths = {"/suat-result": "timetable", "/suat-exams": "exams", "/suat-grades": "grades"}
            if self.headers.get("Host") != host or self.path not in {*paths, "/suat-ready"}:
                self.send_error(404)
                return
            provided = self.headers.get("Authorization", "")
            if not compare_digest(provided.encode("latin-1"), f"Bearer {token}".encode()):
                self.send_error(403)
                return
            if cancelled.is_set() or monotonic() >= deadline or result.done():
                self.send_error(410)
                return
            if self.path == "/suat-ready":
                version = self.headers.get("X-UniLife-Version", "")
                version = version if re.fullmatch(r"\d{1,3}\.\d{1,3}\.\d{1,3}", version) else "legacy"
                if isinstance(course_page_open, BrowserConnection):
                    course_page_open.version = version
                if automatic and version == "legacy":
                    with write_lock:
                        skipped.extend(s for s in pending if s != "timetable")
                        pending[:] = [s for s in pending if s == "timetable"]
                        if not pending and not result.done():
                            result.set_result(BrowserTable(b"", None, skipped=tuple(skipped)))
                course_page_open.set()
                self.send_response(204)
                self.send_header(
                    "X-UniLife-Mode", "auto" if automatic and version != "legacy" else "manual"
                )
                self.send_header("X-UniLife-Next", pending[0] if pending else "done")
                self.send_header("Access-Control-Expose-Headers", "X-UniLife-Mode, X-UniLife-Next")
                self.end_headers()
                return

            try:
                size = int(self.headers.get("Content-Length", ""))
            except ValueError:
                self.send_error(411)
                return
            if not 0 < size <= MAX_BYTES:
                self.send_error(413)
                return
            kind = paths[self.path]
            if self.headers.get_content_type() != (
                "text/csv" if kind == "timetable" else "application/json"
            ):
                self.send_error(415)
                return
            try:
                payload = self.rfile.read(size)
                decoded = payload.decode("utf-8-sig")
                if kind != "timetable":
                    from .academic import Exam, Grade

                    rows = json.loads(decoded)
                    if rows != {"unavailable": True}:
                        if not isinstance(rows, list) or len(rows) > 3000:
                            raise ValueError()
                        rows = tuple(
                            (Exam if kind == "exams" else Grade).model_validate(x) for x in rows
                        )
            except (ValueError, socket.timeout, OSError):
                self.send_error(400)
                return
            if len(payload) != size or not payload.strip():
                self.send_error(400)
                return
            with write_lock:
                if cancelled.is_set() or monotonic() >= deadline or result.done():
                    self.send_error(410)
                    return
                if not pending or pending[0] != kind:
                    self.send_error(409)
                    return
                if kind == "timetable":
                    parts[kind] = payload
                    head = self.headers.get("X-UniLife-Term-Start", "")
                    first_monday = head if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", head) else None
                elif isinstance(rows, dict):
                    skipped.append(kind)
                else:
                    parts[kind] = rows
                pending.pop(0)
                self.send_response(204)
                self.send_header("X-UniLife-Next", pending[0] if pending else "done")
                self.send_header("Access-Control-Expose-Headers", "X-UniLife-Next")
                self.end_headers()
                if not pending:
                    result.set_result(
                        BrowserTable(
                            parts.get("timetable", b""),
                            first_monday,
                            parts.get("exams", ()),
                            parts.get("grades", ()),
                            tuple(skipped),
                        )
                    )

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as bridge:
        host = f"127.0.0.1:{bridge.server_port}"
        bridge.timeout = 0.3
        deadline = monotonic() + timeout
        if cancelled.is_set():
            raise ValueError("已取消教务同步。")
        if not webbrowser.open(f"http://{host}/suat-connect#{token}", new=2):
            raise ValueError("未能打开系统默认浏览器。请检查系统默认浏览器设置。")
        while monotonic() < deadline and not cancelled.is_set():
            if result.done():
                return result.result()
            bridge.handle_request()
        if cancelled.is_set():
            raise ValueError("已取消教务同步。")
        if result.done():
            return result.result()
    if parts:
        return BrowserTable(
            parts.get("timetable", b""),
            first_monday,
            parts.get("exams", ()),
            parts.get("grades", ()),
            tuple(skipped + pending),
        )
    raise ValueError("默认浏览器同步已超时。请确认扩展已加载，完成学校登录后重新导入。")
