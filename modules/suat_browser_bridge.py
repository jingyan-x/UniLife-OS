"""Receive one user-confirmed timetable from the normal browser's extension."""
from concurrent.futures import Future
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import secrets
import socket
from threading import Event, Lock
from time import monotonic
import webbrowser

from modules.schedule_import import MAX_BYTES

_CONNECT_PAGE = """<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>连接 UniLife 教务同步</title>
<body data-unilife-suat-bridge style="max-width:40rem;margin:10vh auto;padding:0 1.5rem;font:1rem/1.7 system-ui,sans-serif">
<h1>用默认浏览器同步教务</h1>
<p>UniLife 将在此浏览器打开深理工个人课表。到课表页后，点击「同步到 UniLife」。</p>
<p id="unilife-bridge-status">等待课表扩展连接。如果还没安装扩展，请在 Edge 或 Chrome 的扩展管理页加载项目中的 <code>integrations/suat</code> 文件夹，再刷新本页。也可回到 UniLife 选独立窗口同步。</p>
</body></html>""".encode("utf-8")


def read_from_default_browser(cancelled: Event, course_page_open: Event, *, timeout: float) -> bytes:
    token = secrets.token_hex(32)
    result: Future[bytes] = Future()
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
            self.send_header("Content-Length", str(len(_CONNECT_PAGE)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'")
            self.end_headers()
            self.wfile.write(_CONNECT_PAGE)

        def do_POST(self):
            if self.headers.get("Host") != host or self.path not in {"/suat-ready", "/suat-result"}:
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
                course_page_open.set()
                self.send_response(204)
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
            if self.headers.get_content_type() != "text/csv":
                self.send_error(415)
                return
            try:
                payload = self.rfile.read(size)
                payload.decode("utf-8-sig")
            except (UnicodeError, socket.timeout, OSError):
                self.send_error(400)
                return
            if len(payload) != size or not payload.strip():
                self.send_error(400)
                return
            with write_lock:
                if cancelled.is_set() or monotonic() >= deadline or result.done():
                    self.send_error(410)
                    return
                self.send_response(204)
                self.end_headers()
                result.set_result(payload)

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
    raise ValueError("默认浏览器同步已超时。请确认课表扩展已加载，并在课表页点击「同步到 UniLife」。")
