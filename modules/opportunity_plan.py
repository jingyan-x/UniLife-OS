"""Fit one preparation block before an opportunity's first outstanding step."""
from datetime import date, datetime, time, timedelta

from modules.campus_planning import SLOT_FORMAT
from modules.course_changes import campus_time
from modules.opportunities import start_time
from modules.persistence import append_todo
from modules.personal_timeline import Block, week_view
from modules.schedule_import import CAMPUS_TZ

BUFFER = timedelta(minutes=10)


def due_time(text: str) -> datetime:
    if len(text) == 10:
        # Midnight makes a date-only deadline a conservative planning boundary.
        return datetime.combine(date.fromisoformat(text), time.min, CAMPUS_TZ)
    return campus_time(text)


def linked_step(data: dict, uid: str) -> dict:
    event = data["opportunity_calendar"].get(uid)
    start = start_time(event) if event else None
    if start is None:
        raise ValueError("关联的机会日历节点已移除或日期尚未确认。")
    if event.get("review"):
        raise ValueError("关联日历节点有待确认的变更，请先核对公告。")
    return {"title": event["title"], "due": start.strftime(SLOT_FORMAT) if isinstance(start, datetime) else str(start),
            "source": event["source"], "evidence": ""}


def _free_gaps(now, cutoff, blocks, unknown_days):
    ordered = iter(blocks)
    block = next(ordered, None)
    for offset in range(7):
        day = now.date() + timedelta(days=offset)
        if day in unknown_days:
            continue
        left = max(now, datetime.combine(day, time(8), CAMPUS_TZ))
        right = min(cutoff, datetime.combine(day, time(22), CAMPUS_TZ))
        if left >= right:
            continue
        while block is not None and left < right and (blocked_from := block.start - BUFFER) < right:
            if left < blocked_from:
                yield left, blocked_from
            blocked_until = block.end + BUFFER
            left = max(left, blocked_until)
            if blocked_until >= right:
                break  # Retain a block that may continue into the next day's window.
            block = next(ordered, None)
        if left < right:
            yield left, right


def preview_plan(data: dict, spec: dict, now: datetime, *, saved: dict | None = None, preferred: str = "") -> dict:
    steps = list(spec["steps"])
    if uid := spec["linked"]:
        steps.append(linked_step(data, uid))
    if not steps or len({step["title"] for step in steps}) != len(steps):
        raise ValueError("至少需要一个明确的前置步骤或截止日期，每个步骤的名称须唯一。")
    old_ids = saved["receipt"] if saved else {}
    if saved and (saved["data"]["spec"]["title"] != spec["title"]
                  or set(old_ids["steps"]) != {step["title"] for step in steps}):
        raise ValueError("调整已保存的计划时请沿用事项和步骤名称。新事项可另开一次试算。")
    done = data["todos"]
    remaining = [step for step in steps if not done.get(str(old_ids.get("steps", {}).get(step["title"])), False)]
    if not remaining:
        raise ValueError("这些步骤已全部完成。")
    earliest = min(remaining, key=lambda row: due_time(row["due"]))
    cutoff = due_time(earliest["due"])
    if cutoff <= now:
        raise ValueError(f"「{earliest['title']}」已到计划边界。请核对是否已完成，或补充公告的准确截止时刻。")
    if cutoff.date() > now.date() + timedelta(days=7):
        raise ValueError("首版可试算未来七天以内的步骤。")

    blocks, unknown_days, due, has_schedule = week_view(data, now, omit_todo=old_ids.get("prep"))
    for row in spec["busy"]:
        start, end = campus_time(row["start"]), campus_time(row["end"])
        if end <= start:
            raise ValueError("已知占用的结束时间须晚于开始时间。")
        blocks.append(Block(start, end, row["title"], "personal"))
    gaps = list(_free_gaps(now, cutoff, sorted(blocks), unknown_days))
    duration = timedelta(minutes=spec["minutes"])
    prep_done = done.get(str(old_ids.get("prep")), False)
    previous_start = campus_time(preferred or saved["data"]["start"]) if preferred or saved else None
    fits_previous = previous_start and any(a <= previous_start and previous_start + duration <= b for a, b in gaps)
    start = previous_start if prep_done or fits_previous else None
    ready = now + BUFFER
    if start is None:
        start = next((max(a, ready) for a, b in gaps if b - max(a, ready) >= duration), None)
    longest = max((int((b - max(a, ready)).total_seconds() // 60) for a, b in gaps if b > ready), default=0)
    return {"spec": spec, "steps": steps, "start": start.strftime(SLOT_FORMAT) if start else "",
            "end": (start + duration).strftime(SLOT_FORMAT) if start else "", "longest": longest,
            "first_step": earliest["title"], "first_due": earliest["due"], "has_schedule": has_schedule,
            "unknown_days": [str(day) for day in unknown_days], "due": due[:12]}


def commit_plan(data: dict, plan: dict, now: datetime, saved: dict | None) -> dict:
    # Prefer exactly the previewed block during confirmation. Keep prior IDs for edits.
    receipt = saved["receipt"] if saved else {"prep": None, "steps": {}}
    verified = preview_plan(data, plan["spec"], now, saved=saved, preferred=plan["start"])
    if not verified["start"] or any(verified[key] != plan[key] for key in ("start", "end", "steps")):
        raise ValueError("安排或截止日期已有变化，请重新试算后确认。")
    by_id = {row["id"]: row for row in data["extra_todos"]}

    def upsert(todo_id, title, due):
        if todo_id is None:
            row = append_todo(data, title, due[:10], "🟢 普通", "学习")
        else:
            row = by_id.get(todo_id)
            if row is None:
                raise ValueError("此计划的待办已移除，请结束任务后重新安排。")
        if not data["todos"].get(str(row["id"]), row["done"]):
            row.update(deadline=due[:10], deadline_at=due)
        return row

    prep = upsert(receipt["prep"], f"准备并检查材料 · {plan['spec']['title']}", plan["end"])
    if not data["todos"].get(str(prep["id"]), prep["done"]):
        prep.update(prep_start=plan["start"], prep_minutes=plan["spec"]["minutes"])
    ids = {}
    for step in plan["steps"]:
        row = upsert(receipt["steps"].get(step["title"]), f"{plan['spec']['title']} · {step['title']}", step["due"])
        ids[step["title"]] = row["id"]
    return {"prep": prep["id"], "steps": ids}
