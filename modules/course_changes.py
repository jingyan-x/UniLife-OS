"""Locate dated course occurrences and move one occurrence without editing the series."""
from datetime import date, datetime, time, timedelta

from modules.campus_planning import BUSY, SLOT_FORMAT, slot_availability
from modules.persistence import allocate_course_ids
from modules.schedule import courses_in_week, get_all_courses
from modules.schedule_import import CAMPUS_TZ, WEEKDAYS


def campus_time(text: str) -> datetime:
    try:
        value = datetime.strptime(text, SLOT_FORMAT)
        if text != value.strftime(SLOT_FORMAT) or not 2000 <= value.year <= 2100:
            raise ValueError
    except (TypeError, ValueError) as exc:
        raise ValueError("时间请使用北京时间 YYYY-MM-DD HH:MM。") from exc
    return value.replace(tzinfo=CAMPUS_TZ)


def _on_day(day, courses):
    for row in courses_in_week(courses, day):
        if row["weekday"] == WEEKDAYS[day.weekday()] and row.get("date", day.isoformat()) == day.isoformat():
            yield row


def find_occurrences(day: date, courses=None) -> list[dict]:
    rows = []
    for row in _on_day(day, get_all_courses() if courses is None else courses):
        rows.append({key: row[key] for key in ("id", "course", "time", "location")} | {"date": day.isoformat()})
    return rows


def preview_course_change(course_id: int, old_day: date, start: datetime, minutes: int, location: str,
                          courses=None) -> dict:
    if not 5 <= minutes <= 480 or not location.strip() or len(location) > 120:
        raise ValueError("新课次须有教室与 5–480 分钟的时长。")
    courses = get_all_courses() if courses is None else courses
    matches = [row for row in find_occurrences(old_day, courses) if row["id"] == course_id]
    if len(matches) != 1:
        raise ValueError("旧日期和课程 ID 须定位到唯一的一次课。")
    end = start + timedelta(minutes=minutes)
    if end.date() != start.date():
        raise ValueError("单次课须在同一天内结束。")
    old = matches[0]
    same_day = [row for row in _on_day(start.date(), courses)
                if not (row["id"] == course_id and start.date() == old_day)]
    state, reason = slot_availability([(start, end)], same_day)[0] if same_day else (None, "")
    new = {"date": start.date().isoformat(), "weekday": WEEKDAYS[start.weekday()],
           "time": f"{start:%H:%M}-{end:%H:%M}", "location": location.strip()}
    if all(old[key] == new[key] for key in ("date", "time", "location")):
        raise ValueError("新日期、时段和教室与原课次相同。")
    return {"old": old, "new": new, "conflict": reason if state else "", "overlap": state == BUSY}


def apply_course_change(data: dict, planned: dict) -> int:
    old = planned["old"]
    new = planned["new"]
    start_text, end_text = new["time"].split("-")
    start = campus_time(f"{new['date']} {start_text}")
    end = datetime.combine(start.date(), time.fromisoformat(end_text), CAMPUS_TZ)
    courses = get_all_courses(data)
    current = preview_course_change(old["id"], date.fromisoformat(old["date"]), start,
                                    int((end - start).total_seconds() // 60), new["location"], courses)
    if current != planned:
        raise ValueError("课表或冲突情况已更新，请重新预览调课。")
    original = next(row for row in courses if row["id"] == old["id"])
    course = {key: original[key] for key in ("course", "teacher", "type") if key in original}
    course |= {"teacher": original.get("teacher", ""), "type": original.get("type", "选修"), **new,
               "id": allocate_course_ids(data, 1).start}
    data["course_skips"].setdefault(str(old["id"]), []).append(old["date"])
    data["extra_courses"].append(course)
    return course["id"]
