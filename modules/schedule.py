"""Read the same personal timetable from the UI and Agent tools."""
from datetime import date, datetime, time, timedelta
import os
import re

from modules.persistence import load_user_data
from modules.schedule_import import CAMPUS_TZ, WEEKDAYS
from modules.seed_data import build_schedule_seed


def campus_today() -> date:
    return datetime.now(CAMPUS_TZ).date()


def schedule_source() -> str | None:
    return load_user_data()["schedule_source"]


def _sort_time(value: str) -> tuple[int, int]:
    clock = re.match(r"(\d{1,2}):(\d{2})", value)
    if clock:
        return (0, int(clock[1]) * 60 + int(clock[2]))
    period = re.search(r"\d+", value)
    return (1, int(period[0]) if period else 0)


def get_all_courses(data: dict | None = None) -> list[dict]:
    data = load_user_data() if data is None else data
    show_demo = data["schedule_source"] is None and os.getenv("APP_MODE", "").lower() == "demo"
    base = data["imported_courses"]
    if show_demo:
        base = build_schedule_seed()
    deleted = set(data["deleted_course_ids"])
    updates = data["course_updates"]
    schedule = [dict(course, **updates.get(str(course["id"]), {})) for course in base if course["id"] not in deleted]
    schedule.extend(data["extra_courses"])
    schedule = [dict(row, skip_dates=skips) if (skips := data["course_skips"].get(str(row["id"]))) else row
                for row in schedule]
    order = {day: i for i, day in enumerate(WEEKDAYS)}
    schedule.sort(key=lambda row: (order.get(row["weekday"], 7), _sort_time(row["time"]), row["id"]))
    return schedule


def get_schedule(anchor: date | None = None) -> list[dict]:
    """Get classes for the Monday-to-Sunday week containing the given date."""
    anchor = anchor or campus_today()
    return courses_in_week(get_all_courses(), anchor)


def courses_in_week(courses: list[dict], anchor: date) -> list[dict]:
    """Filter an already loaded schedule snapshot for the week of anchor."""
    monday = anchor - timedelta(days=anchor.weekday())
    out = []
    for row in courses:
        if row.get("date"):
            if not 0 <= (date.fromisoformat(row["date"]) - monday).days < 7:
                continue
        elif row.get("weeks"):
            week = (monday - date.fromisoformat(row["term_start"])).days // 7 + 1
            if week not in row["weeks"]:
                continue
        if row["weekday"] in WEEKDAYS:
            occurrence = row.get("date") or (monday + timedelta(days=WEEKDAYS.index(row["weekday"]))).isoformat()
            if occurrence in row.get("skip_dates", ()):
                continue
        out.append(row)
    return out


def get_today_schedule(*, data: dict | None = None) -> list[dict]:
    today = campus_today()
    return courses_on(today, get_all_courses(data))


def courses_on(day: date, courses: list[dict]) -> list[dict]:
    return [row for row in courses_in_week(courses, day)
            if row["weekday"] == WEEKDAYS[day.weekday()] and row.get("date", day.isoformat()) == day.isoformat()]


def course_slots(day: date, courses: list[dict]):
    for course in courses_on(day, courses):
        try:
            first, last = course["time"].split("-", 1)
            start = datetime.combine(day, time.fromisoformat(first), CAMPUS_TZ)
            end = datetime.combine(day, time.fromisoformat(last), CAMPUS_TZ)
            yield course["course"], (start, end) if end > start else None
        except (TypeError, ValueError):
            yield course["course"], None
