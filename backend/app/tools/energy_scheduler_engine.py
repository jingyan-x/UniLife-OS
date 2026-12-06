"""Deterministic seven-day planner, in local campus minutes."""

from datetime import datetime, time, timedelta, timezone
from uuid import NAMESPACE_URL, uuid5

from ..models.contracts import ScheduleBlock

CAMPUS = timezone(timedelta(hours=8))
WEIGHT = {"low": 1, "medium": 2, "high": 3}
MINUTE = timedelta(minutes=1)


def day_start(day):
    return datetime.combine(day, time.min, CAMPUS)


def gaps(left, right, blocks):
    for b in sorted(blocks, key=lambda x: x.start):
        if b.end <= left:
            continue
        if b.start >= right:
            break
        if b.start > left:
            yield left, b.start
        left = max(left, b.end)
    if left < right:
        yield left, right


def clip_minutes(block, left, right):
    return max(0, (min(block.end, right) - max(block.start, left)) / MINUTE)


def day_totals(blocks, left):
    """Count overlapping minutes once, at their highest concurrent cognitive load."""
    right = left + timedelta(days=1)
    edges = []
    for block in blocks:
        start, end = max(block.start, left), min(block.end, right)
        if start >= end:
            continue
        weight = {"exam": 3, "buffer": 0, "preference": 0}.get(block.kind, WEIGHT[block.cognitive_load])
        edges.extend([(start, weight, 1), (end, weight, -1)])
    active = [0, 0, 0, 0]
    previous = left
    minutes = energy = 0.0
    for moment, weight, change in sorted(edges):
        length = (moment - previous) / MINUTE
        if length and any(active):
            minutes += length
            energy += length * max(i for i, count in enumerate(active) if count)
        active[weight] += change
        previous = moment
    return minutes, energy


def block_for(title, kind, start, end, load, task_id=None):
    key = f"{kind}/{task_id}/{title}/{start.isoformat()}/{end.isoformat()}"
    return ScheduleBlock(
        id=uuid5(NAMESPACE_URL, key),
        task_id=task_id,
        title=title,
        kind=kind,
        start=start,
        end=end,
        cognitive_load=load,
    )


def schedule_tasks(tasks, existing, prior_tasks, budget, now):
    now = now.astimezone(CAMPUS)
    if now.second or now.microsecond:
        now = now.replace(second=0, microsecond=0) + MINUTE
    days = [day_start(now.date() + timedelta(days=i)) for i in range(7)]
    horizon = days[-1] + timedelta(days=1)
    occupied = list(existing)
    buffers = []
    for b in sorted(existing, key=lambda b: (b.end, str(b.id))):
        if b.kind != "exam" and not (b.kind == "class" and b.cognitive_load == "high"):
            continue
        for a, z in list(gaps(max(b.end, now), min(b.end + 30 * MINUTE, horizon), occupied)):
            if a >= z:
                continue
            rest = block_for("课后恢复", "buffer", a, z, "low")
            buffers.append(rest)
            occupied.append(rest)

    known = {t.id: t for t in [*prior_tasks, *tasks]}
    pending = {t.id: t for t in tasks if not t.completed}
    placed, blocked, replaced = [], {}, []
    while pending:
        ready = [t for t in pending.values() if not any(dep in pending for dep in t.depends_on)]
        if not ready:
            blocked.update({str(key): "前置任务存在循环或依赖循环" for key in pending})
            break
        task = min(ready, key=lambda t: (t.deadline, str(t.id)))
        del pending[task.id]
        earliest = now
        for dep in task.depends_on:
            previous = known.get(dep)
            rows = [b for b in occupied if b.task_id == dep and b.kind == "task"]
            if previous and previous.completed:
                continue
            if (
                not previous
                or str(dep) in blocked
                or not rows
                or max(b.end for b in rows) <= now
                or sum((b.end - b.start) / MINUTE for b in rows) < previous.estimated_minutes
            ):
                blocked[str(task.id)] = "前置任务尚未完成或排期不足"
                break
            earliest = max(earliest, max(b.end for b in rows))
        if str(task.id) in blocked:
            continue
        overdue = task.deadline <= now
        cutoff = horizon if overdue else min(task.deadline, horizon)
        old = [b for b in occupied if b.task_id == task.id and b.kind == "task" and b.end > now]
        available = [b for b in occupied if b not in old]
        used_by_day = {day: day_totals(available, day)[1] for day in days}
        weight = WEIGHT[task.cognitive_load]
        remaining, tentative = task.estimated_minutes, []
        while remaining:
            choices = []
            for day in days:
                start, end = max(earliest, day + 8 * 60 * MINUTE), min(cutoff, day + 22 * 60 * MINUTE)
                if end <= start:
                    continue
                used = used_by_day[day]
                allowance = int((budget - used) // weight)
                for a, z in gaps(start, end, available + tentative):
                    length = min(remaining, allowance, int((z - a) / MINUTE), 60)
                    minimum = (
                        task.micro_starter.minutes
                        if not tentative and task.micro_starter
                        else min(15, remaining)
                    )
                    if length >= min(minimum, remaining):
                        choices.append((used if overdue else 0, a, length))
                        break
            if not choices:
                blocked[str(task.id)] = "可用时段或精力预算不足"
                break
            _, start, length = min(choices)
            tentative.append(
                block_for(task.title, "task", start, start + length * MINUTE, task.cognitive_load, task.id)
            )
            used_by_day[day_start(start.astimezone(CAMPUS).date())] += length * weight
            remaining -= length
        if not remaining:
            placed.extend(tentative)
            replaced.extend(old)
            occupied = available + tentative
    return placed, buffers if placed else [], blocked, replaced


def reschedule_overdue_tasks(tasks, blocks, budget, now):
    overdue = [task for task in tasks if not task.completed and task.deadline < now]
    return schedule_tasks(overdue, blocks, tasks, budget, now)
