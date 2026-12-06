"""Quantify one local week in minutes before asking a model for advice."""

from datetime import timedelta

from ..models.contracts import (
    EnergyTask,
    WeekDelta,
    WeekMetrics,
    WhatIfSimulationResult,
)
from .energy_scheduler_engine import WEIGHT, clip_minutes, day_start, day_totals
from .calendar import calendar_snapshot, reserved_blocks


def _spread(total, days):
    quotient, remainder = divmod(total, days)
    return [quotient + int(i < remainder) for i in range(days)]


def calculate(request, tasks, blocks, budget):
    monday = day_start(request.week_start)
    minutes, energy = [0.0] * 7, [0.0] * 7
    courses = {}
    for i in range(7):
        left, right = monday + timedelta(days=i), monday + timedelta(days=i + 1)
        intervals = [b for b in blocks if b.start < right and b.end > left]
        minutes[i], energy[i] = day_totals(intervals, left)
        for b in intervals:
            if b.kind == "class" and b.credits is not None:
                courses.setdefault(b.course_id or b.id, (round(b.credits * 60), WEIGHT[b.cognitive_load]))
    for amount, weight in courses.values():
        for i, share in enumerate(_spread(amount, 5)):
            minutes[i] += share
            energy[i] += share * weight
    for task in tasks:
        if task.completed or not monday <= task.deadline < monday + timedelta(days=7):
            continue
        booked = sum(
            clip_minutes(b, monday, monday + timedelta(days=7)) for b in blocks if b.task_id == task.id
        )
        remaining = max(0, task.estimated_minutes - booked)
        day = (task.deadline.astimezone(monday.tzinfo).date() - request.week_start).days
        minutes[day] += remaining
        energy[day] += remaining * WEIGHT[task.cognitive_load]

    def metrics():
        # Two hours a day reserved for meals/personal care, then eight hours for sleep.
        return WeekMetrics(
            weekly_free_study_hours=round(sum(max(0, 840 - m) for m in minutes) / 60, 2),
            high_load_days=sum(e > budget for e in energy),
            weekly_rest_hours=round(sum(max(0, min(480, 1320 - m)) for m in minutes) / 60, 2),
        )

    baseline = metrics()
    for addition in request.additions:
        for i, share in enumerate(
            _spread(addition.weekly_contact_minutes + addition.weekly_study_minutes, 5)
        ):
            minutes[i] += share
            energy[i] += share * WEIGHT[addition.cognitive_load]
    scenario = metrics()
    delta = WeekDelta(**{k: round(v - getattr(baseline, k), 2) for k, v in scenario.model_dump().items()})
    return WhatIfSimulationResult(
        week_start=request.week_start,
        baseline=baseline,
        scenario=scenario,
        delta=delta,
        assumptions=[
            "北京时间周一至周日；每天预留生活 2 小时和睡眠 8 小时。重叠时段只计一次。",
            "已排课程每学分估计每周额外自习 60 分钟，同一 course_id 只计一次；常规任务未排部分按到期日计。",
            "新增项均在所选周有效，明确的周课内外分钟数平分到五个工作日，学分不再重复计时。",
            f"每日精力预算 {budget} 加权分钟，低/中/高权重 1/2/3，重叠取较高负荷。",
        ],
    )


def simulate_snapshot(store, request):
    _, rows, blocks = calendar_snapshot(store, "profile", "task", "memory")
    if not rows["profile"]:
        from ..agents.harness import RequestError

        raise RequestError(422, "profile_required", "请先设置每日精力预算。")
    # Only the 14-hour study window can be displaced. Night-time is reserved in the baseline.
    windows = reserved_blocks(rows["memory"], request.week_start, request.week_start + timedelta(days=7))
    for i in range(7):
        day = day_start(request.week_start + timedelta(days=i))
        for window in windows:
            start = max(day + timedelta(hours=8), window.start)
            end = min(day + timedelta(hours=22), window.end)
            if start < end:
                blocks.append(window.model_copy(update={"start": start, "end": end}))
    result = calculate(
        request,
        [EnergyTask.model_validate(t) for t in rows["task"]],
        blocks,
        rows["profile"][0]["daily_energy_budget"],
    )
    if windows:
        result.assumptions.append("已记住的固定安排占用 08:00–22:00 内的可用时间，重叠部分只计一次。")
    left = day_start(request.week_start)
    if any(b.school and b.kind == "class" and not b.load_reason and b.end > left
           and b.start < left + timedelta(days=7) for b in blocks):
        result.assumptions.append("未评估的教务课程暂按导入负荷估算，可在周历评估并确认。")
    return result
