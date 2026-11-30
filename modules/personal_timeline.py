"""Project saved records into occupied intervals and separately report due dates."""
from datetime import datetime, timedelta
from typing import NamedTuple

from modules.course_changes import campus_time
from modules.schedule import course_slots, get_all_courses


class Block(NamedTuple):
    start: datetime
    end: datetime
    title: str
    kind: str


def planned_blocks(data: dict, *, omit_kind: str = "", omit_todo: int | None = None) -> list[Block]:
    blocks = []
    for task in data["planning_tasks"].values():
        saved = task.get("saved", {})
        if saved.get("kind") == "meeting" and omit_kind != "meeting":
            row = saved["data"]
            start = campus_time(row["start"])
            blocks.append(Block(start, start + timedelta(minutes=row["minutes"]), row["title"], "meeting"))
    if omit_kind != "fitness":
        for row in data["fitness_plan"].get("training", []):
            start = campus_time(row["start"])
            blocks.append(Block(start, start + timedelta(minutes=row["minutes"]), row["sport"], "fitness"))
    for row in data["extra_todos"]:
        if row["id"] == omit_todo or data["todos"].get(str(row["id"]), row["done"]) or not row.get("prep_start"):
            continue
        start = campus_time(row["prep_start"])
        blocks.append(Block(start, start + timedelta(minutes=row["prep_minutes"]), row["task"], "preparation"))
    return blocks


def week_view(data: dict, now: datetime, *, omit_todo: int | None = None):
    last = now.date() + timedelta(days=6)
    courses = get_all_courses(data)
    blocks = [block for block in planned_blocks(data, omit_todo=omit_todo)
              if block.end > now and block.start.date() <= last]
    unknown_days = {}
    for offset in range(7):
        day = now.date() + timedelta(days=offset)
        for title, span in course_slots(day, courses):
            if span:
                blocks.append(Block(*span, title, "course"))
            else:
                unknown_days.setdefault(day, []).append(title)
    first_iso, last_iso = now.date().isoformat(), last.isoformat()
    due = [{"title": row["task"], "date": row.get("deadline_at", row["deadline"])} for row in data["extra_todos"]
           if first_iso <= row["deadline"] <= last_iso and not data["todos"].get(str(row["id"]), row["done"])]
    due.extend({"title": row["title"], "date": row["when"]} for row in data["opportunity_calendar"].values()
               if row["when"] and first_iso <= row["when"][:10] <= last_iso)
    return blocks, unknown_days, sorted(due, key=lambda row: row["date"]), bool(courses or data["schedule_source"])
