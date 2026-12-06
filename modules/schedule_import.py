"""Turn timetable files into validated, provider-independent course records."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
from zoneinfo import ZoneInfo

from backend.app.tools.suat_edu.tables import (
    MAX_BYTES, MAX_ROWS, SUAT_PORTAL as SUAT_PORTAL, SUAT_TIMETABLE as SUAT_TIMETABLE,
    WEEKDAYS as WEEKDAYS, _course, _delimited, _tabular_rows,
)

CAMPUS_TZ = ZoneInfo("Asia/Shanghai")


def parse_timetable(name: str, payload: bytes, *, term_start: date | None = None,
                    calendar_from: date | None = None) -> list[dict]:
    """Parse row-based CSV/TSV/Excel or dated iCalendar events before any writes."""
    if not payload or len(payload) > MAX_BYTES:
        raise ValueError("请选择 4 MB 以内的非空课表")
    if term_start is not None and term_start.weekday() != 0:
        raise ValueError("学期首周日期须为周一")
    ext = Path(name).suffix.lower()
    try:
        if ext in (".csv", ".tsv"):
            return _tabular_rows(_delimited(payload), term_start)
        if ext == ".xlsx":
            from openpyxl import load_workbook

            with ZipFile(BytesIO(payload)) as archive:
                if sum(item.file_size for item in archive.infolist()) > 32 * 1024 * 1024:
                    raise ValueError("Excel 解包后过大，请只保留课程表")
            book = load_workbook(BytesIO(payload), read_only=True, data_only=True, keep_links=False)
            try:
                sheets = (sheet.iter_rows(max_col=80, values_only=True) for sheet in book.worksheets)
                return _tabular_rows(sheets, term_start)
            finally:
                book.close()
        if ext == ".xls":
            from xlrd import XL_CELL_DATE, open_workbook, xldate_as_datetime

            with open_workbook(file_contents=payload, on_demand=True) as book:
                def xls_rows(sheet):
                    for index in range(sheet.nrows):
                        yield [xldate_as_datetime(cell.value, book.datemode) if cell.ctype == XL_CELL_DATE
                               else cell.value for cell in sheet.row(index)]

                return _tabular_rows((xls_rows(book.sheet_by_index(i)) for i in range(book.nsheets)), term_start)
        if ext == ".ics":
            return _calendar(payload, calendar_from or term_start or date.today())
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("无法读取课表文件，请确认格式正确并重新导出") from exc
    raise ValueError("请选择 CSV、TSV、XLSX、XLS 或 ICS 文件")


def _calendar(payload: bytes, start: date) -> list[dict]:
    from icalendar import Calendar
    import recurring_ical_events

    calendar = Calendar.from_ical(payload)
    for event in calendar.walk("VEVENT"):
        rule = event.get("RRULE")
        if rule and any(str(freq).upper() not in {"DAILY", "WEEKLY", "MONTHLY", "YEARLY"}
                        for freq in rule.get("FREQ", [])):
            raise ValueError("课表日历仅支持按天、周、月或年重复的事件")
    end_date = start + timedelta(weeks=26)
    matches = recurring_ical_events.of(calendar).between(
        datetime.combine(start, time.min, CAMPUS_TZ), datetime.combine(end_date, time.min, CAMPUS_TZ),
    )
    if len(matches) > MAX_ROWS:
        raise ValueError(f"日历包含超过 {MAX_ROWS} 个事件，请缩小文件范围")
    results = []
    for event in matches:
        if str(event.get("STATUS", "")).upper() == "CANCELLED":
            continue
        begin, end = event.start, event.end
        if not isinstance(begin, datetime) or not isinstance(end, datetime):
            continue
        begin = begin.astimezone(CAMPUS_TZ) if begin.tzinfo else begin
        end = end.astimezone(CAMPUS_TZ) if end.tzinfo else end
        if begin.date() != end.date() or not start <= begin.date() < end_date:
            continue
        results.append(_course({"course": str(event.get("SUMMARY", "")), "date": begin.date(),
                                "start": begin.time(), "end": end.time(),
                                "location": str(event.get("LOCATION", ""))}, None))
    if not results:
        raise ValueError("从所选开始日期起的 26 周内，没有带具体时间的课程事件")
    return results
