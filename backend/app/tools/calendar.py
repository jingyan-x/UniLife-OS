from datetime import timedelta
from uuid import UUID, uuid5

from ..models.contracts import EnergyTask, ScheduleBlock, ScheduleView
from .energy_scheduler_engine import MINUTE, day_start


def reserved_blocks(memories, start, end):
    """Project confirmed weekly rules into a half-open range, including overnight intervals."""
    left, right = day_start(start), day_start(end)
    blocks = []
    for rule in memories:
        if rule["kind"] != "unavailable":
            continue
        day = start - timedelta(days=1)
        while day < end:
            if day.isoweekday() in rule["weekdays"]:
                a = day_start(day) + rule["start_minute"] * MINUTE
                z = day_start(day) + rule["end_minute"] * MINUTE
                if z <= a:
                    z += timedelta(days=1)
                if a < right and z > left:
                    blocks.append(
                        ScheduleBlock(
                            id=uuid5(UUID(rule["id"]), day.isoformat()),
                            title=rule["title"],
                            kind="preference",
                            cognitive_load="low",
                            start=a,
                            end=z,
                        )
                    )
            day += timedelta(days=1)
    return blocks


def schedule_view(store, start, end):
    from ..agents.harness import RequestError

    if not 1 <= (end - start).days <= 366:
        raise RequestError(422, "invalid_range", "每次请选择 1 至 366 天。")
    _, rows = store.snapshot("block", "task", "memory")
    a, z = day_start(start), day_start(end)
    blocks = [
        b for row in rows["block"] if (b := ScheduleBlock.model_validate(row)).start < z and b.end > a
    ]
    ids = {b.task_id for b in blocks}
    tasks = [
        t
        for row in rows["task"]
        if (t := EnergyTask.model_validate(row)).id in ids or a <= t.deadline < z
    ]
    reserved = reserved_blocks(rows["memory"], start, end)
    conflicts = [
        f"{b.title} 与「{r.title}」时间重叠"
        for b in blocks
        for r in reserved
        if b.start < r.end and r.start < b.end
    ]
    return ScheduleView(
        tasks=tasks,
        blocks=sorted(blocks + reserved, key=lambda b: b.start),
        conflicts=list(dict.fromkeys(conflicts)),
    )
