from datetime import date, time
from io import BytesIO

from openpyxl import Workbook
import pytest

from modules.persistence import import_courses
from modules.schedule import get_all_courses, get_schedule
from modules.schedule_import import parse_timetable
from modules.tools import execute_tool


def test_personal_timetable_flows_through_dashboard_and_agent_data(tmp_data_file, monkeypatch):
    monkeypatch.setenv("APP_MODE", "demo")
    assert get_all_courses()  # The demo fixture is available until a personal import.
    execute_tool("add_course", {"weekday": "周二", "time": "10:00-11:00", "course": "自习", "location": "图书馆"})
    payload = (
        "课程名称,星期,开始节数,结束节数,教师,周数\n"
        "数据结构,1,1,2,李老师,1-16(单周)\n"
        "数据结构,1,1,2,李老师,1-16(单周)\n"
    ).encode("gb18030")
    courses = parse_timetable("SUAT-personal-timetable.csv", payload, term_start=date(2026, 9, 7))
    assert import_courses(courses, source="深圳理工大学教务") == 1
    assert import_courses(courses, source="深圳理工大学教务") == 0
    assert [c["course"] for c in get_schedule(date(2026, 9, 7))] == ["数据结构", "自习"]
    assert [c["course"] for c in get_schedule(date(2026, 9, 14))] == ["自习"]
    assert "数据结构" in execute_tool("query_schedule", {"week_of": "2026-09-07", "day": "周一"})
    assert "数据结构" not in execute_tool("query_schedule", {"week_of": "2026-09-14"})

    row = next(c for c in get_all_courses() if c["course"] == "数据结构")
    execute_tool("update_course", {"course_id": row["id"], "location": "教学楼 B"})
    import_courses(courses, source="深圳理工大学教务", replace=True)
    assert get_schedule(date(2026, 9, 7))[0]["location"] == "教学楼 B"
    execute_tool("delete_course", {"course_id": row["id"]})
    assert [c["course"] for c in get_all_courses()] == ["自习"]


def test_xlsx_dated_class_and_ics_exceptions(tmp_data_file):
    book = Workbook()
    sheet = book.active
    sheet.append(["课程名称", "上课日期", "开始时间", "结束时间", "教师"])
    sheet.append(["线性代数", date(2026, 9, 7), time(9, 30), time(11), "王老师"])
    buffer = BytesIO()
    book.save(buffer)
    assert import_courses(parse_timetable("export.xlsx", buffer.getvalue()), source="Excel") == 1
    dtstart = date(2026, 9, 7)
    payload = "\r\n".join([
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//UniLife//Test//EN", "BEGIN:VEVENT", "UID:course-a",
        "DTSTAMP:20260901T000000Z", "DTSTART:20260908T010000Z", "DTEND:20260908T023000Z",
        "SUMMARY:离散数学", "RRULE:FREQ=WEEKLY;COUNT=3", "EXDATE:20260915T010000Z",
        "END:VEVENT", "END:VCALENDAR", "",
    ]).encode()
    ics = parse_timetable("export.ics", payload, calendar_from=dtstart)
    assert import_courses(ics, source="iCalendar") == 2
    assert [(row["course"], row["time"]) for row in get_schedule(dtstart)] == [
        ("线性代数", "09:30-11:00"), ("离散数学", "09:00-10:30"),
    ]
    assert get_schedule(date(2026, 9, 14)) == []
    assert get_schedule(date(2026, 9, 21))[0]["date"] == "2026-09-22"


@pytest.mark.parametrize("payload", [
    "课程,星期,时间\n可用课,周一,09:00-10:00\n坏课,下周,08:00-07:00\n",
    "课程,星期,时间,周次\n无首周日期,周一,09:00-10:00,1-16\n",
    "姓名,学号\n学生,12345\n",
])
def test_bad_file_cannot_partially_replace_timetable(payload, tmp_data_file):
    before = tmp_data_file.read_bytes()
    with pytest.raises(ValueError):
        import_courses(parse_timetable("invalid.csv", payload.encode()), source="测试", replace=True)
    assert tmp_data_file.read_bytes() == before
