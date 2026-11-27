"""Read a personal timetable after the user signs in on the university's site."""
from __future__ import annotations

from concurrent.futures import Future
import csv
from io import StringIO
import logging
import re
from threading import Event, Thread
from time import monotonic
from urllib.parse import urlsplit

from config import BASE_DIR
from modules.schedule_import import MAX_BYTES, MAX_ROWS, SUAT_TIMETABLE
from modules.suat_browser_bridge import read_from_default_browser

_READER = BASE_DIR / "integrations" / "suat" / "timetable.js"
_LOGIN_SECONDS = 300
_LIST_VIEW = re.compile(r"^(列表|列表模式|列表视图)$")
logger = logging.getLogger(__name__)


class SuatSyncError(ValueError):
    pass


class SuatSync:
    """A cancellable sign-in and import operation scoped to one UI session."""

    def __init__(self, *, use_default_browser: bool = True) -> None:
        self.use_default_browser = use_default_browser
        self.result: Future[bytes] = Future()
        self.cancelled = Event()
        self.course_page_open = Event()
        Thread(target=self._run, name="suat-timetable", daemon=True).start()

    def _run(self) -> None:
        try:
            if self.use_default_browser:
                result = read_from_default_browser(self.cancelled, self.course_page_open, timeout=_LOGIN_SECONDS)
            else:
                from playwright.sync_api import sync_playwright

                with sync_playwright() as playwright:
                    browser = _open_browser(playwright.chromium)
                    try:
                        result = read_school_timetable(browser, SUAT_TIMETABLE, self.cancelled, self.course_page_open)
                    finally:
                        browser.close()
        except ModuleNotFoundError:
            self.result.set_exception(SuatSyncError("缺少 Playwright，请安装项目依赖后重新打开应用。"))
        except ValueError as exc:
            self.result.set_exception(SuatSyncError(str(exc)))
        except Exception as exc:
            logger.warning("SUAT sign-in browser failed: %s", type(exc).__name__)
            self.result.set_exception(SuatSyncError("连接教务系统失败，请确认校园网络可用，然后重试。"))
        else:
            self.result.set_result(result)


def _open_browser(chromium):
    from playwright.sync_api import Error

    for channel in ("msedge", "chrome", None):
        try:
            return chromium.launch(headless=False, channel=channel, timeout=12_000)
        except Error:
            continue
    raise SuatSyncError("无法启动浏览器。请安装 Edge、Chrome，或运行 python -m playwright install chromium。")


def read_school_timetable(browser, entry_url: str, cancelled: Event, course_page_open: Event,
                          *, timeout: float = _LOGIN_SECONDS) -> bytes:
    """Read only rendered timetable fields from the original school's course route."""
    from playwright.sync_api import Error, TimeoutError as BrowserTimeout

    source = _READER.read_text(encoding="utf-8")
    evaluate = f"() => {{ {source}\n return readSuatTimetable(); }}"
    school = urlsplit(entry_url)
    deadline = monotonic() + timeout
    last_rows = None
    course_seen_at = None
    tried_list_view = False
    context = browser.new_context(accept_downloads=False)
    try:
        if cancelled.is_set():
            raise SuatSyncError("已取消教务同步。")
        page = context.new_page()
        try:
            page.goto(entry_url, wait_until="domcontentloaded", timeout=min(20_000, timeout * 1000))
        except BrowserTimeout:
            pass  # Login redirects can still finish in the visible window.

        while monotonic() < deadline:
            if cancelled.is_set():
                raise SuatSyncError("已取消教务同步。")
            if not context.pages:
                raise SuatSyncError("教务登录窗口已关闭。")
            rows = None
            for tab in context.pages:
                for frame in tab.frames:
                    route = urlsplit(frame.url)
                    if (route.scheme, route.netloc) != (school.scheme, school.netloc):
                        continue
                    if route.path != school.path and not route.path.startswith(school.path + "/"):
                        continue
                    course_page_open.set()
                    if course_seen_at is None:
                        course_seen_at = monotonic()
                    try:
                        rows = frame.evaluate(evaluate)
                    except Error:
                        pass  # The view may be loading or may need the list view.
                    if rows:
                        break
                    if not tried_list_view and monotonic() - course_seen_at >= 2:
                        button = frame.get_by_role("button", name=_LIST_VIEW)
                        try:
                            if button.count() == 1 and button.is_visible():
                                tried_list_view = True
                                button.click(timeout=1000)
                        except Error:
                            pass  # The user can still choose a view from the school window.
                if rows:
                    break
            if rows and rows == last_rows:
                if len(rows) <= 1 or len(rows) > MAX_ROWS + 1:
                    raise SuatSyncError("读取到的课程条数超出支持范围。")
                output = StringIO(newline="")
                csv.writer(output).writerows(rows)
                payload = output.getvalue().encode("utf-8")
                if len(payload) > MAX_BYTES:
                    raise SuatSyncError("读取到的课表过大。")
                return payload
            last_rows = rows
            try:
                context.pages[-1].wait_for_timeout(750)
            except (Error, IndexError):
                continue
    finally:
        context.close()
    if course_page_open.is_set():
        raise SuatSyncError("未读到课程。请确认课表内有课程，并尝试切换到列表或学期网格视图。")
    raise SuatSyncError("等待登录超时。请重新同步，并在学校窗口完成登录后打开个人课表。")
