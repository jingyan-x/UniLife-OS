import json
from datetime import timedelta

from pydantic import Field, model_validator

from ..models.contracts import Contract, EnergyTask, FieldChange, ScheduleBlock
from ..tools.documents import read_text
from ..tools.energy_scheduler_engine import CAMPUS, reschedule_overdue_tasks, schedule_tasks
from ..tools.calendar import reserved_blocks
from .harness import RequestError


class TaskDraft(EnergyTask):
    vague: bool

    @model_validator(mode="after")
    def starter_for_vague_task(self):
        if self.vague and not self.micro_starter:
            raise ValueError("模糊任务需要一个不超过15分钟的具体微启动动作")
        return self


class Workload(Contract):
    new_tasks: list[TaskDraft] = Field(max_length=30)
    existing_ids: list[str] = Field(max_length=100)


async def plan_energy(deps, request, overdue=False):
    revision, state = deps.store.snapshot("profile", "task", "block", "memory")
    if not state["profile"]:
        raise RequestError(422, "profile_required", "请设置每日精力预算。")
    prior = [EnergyTask.model_validate(t) for t in state["task"]]
    blocks = [ScheduleBlock.model_validate(b) for b in state["block"]]
    budget = state["profile"][0]["daily_energy_budget"]
    now = deps.now()
    start = now.astimezone(CAMPUS).date()
    blocks.extend(reserved_blocks(state["memory"], start, start + timedelta(days=7)))
    if overdue:
        placed, buffers, blocked, removed = reschedule_overdue_tasks(prior, blocks, budget, now)
        tasks = []
    else:
        source = "\n".join([request.text or "", *[await read_text(deps, key) for key in request.file_ids]])
        workload = await deps.infer(
            deps.models.strong,
            Workload,
            "根据用户请求提取可执行任务和明确的截止时间。已有任务使用其 ID；新任务给独立 UUID。"
            "识别模糊描述，生成15分钟内可做且有明确成果的微动作。提供耗时估计、认知负荷及明确依赖。"
            "未明确完成的任务不得标记为完成；缺少日期时不要虚构任务。",
            json.dumps(
                {
                    "now": now.isoformat(),
                    "request": deps.evidence(source),
                    "preferences": deps.evidence(json.dumps([m["title"] for m in state["memory"]], ensure_ascii=False)),
                    "tasks": deps.evidence(json.dumps(state["task"], ensure_ascii=False)),
                },
                ensure_ascii=False,
            ),
        )
        by_id = {str(t.id): t for t in prior}
        tasks = [
            EnergyTask.model_validate(
                t.model_dump(exclude={"vague"}, exclude_none=True) | {"completed": False}
            )
            for t in workload.new_tasks
        ]
        keys = [str(t.id) for t in tasks]
        if (
            len(set(keys)) != len(keys)
            or any(key in by_id for key in keys)
            or any(key not in by_id for key in workload.existing_ids)
        ):
            raise RequestError(422, "invalid_tasks", "任务编号有冲突或无法匹配。")
        placed, buffers, blocked, removed = schedule_tasks(
            tasks + [by_id[key] for key in workload.existing_ids], blocks, prior, budget, now
        )
    if not placed:
        return (
            "没有需要调整的时段。"
            if not blocked
            else "未能排入：" + "、".join(sorted(set(blocked.values())))
        )
    placed_ids = {b.task_id for b in placed}
    changes = [
        FieldChange(field=f"移除旧时段 · {b.title}", before=b.start.isoformat(), after=None)
        for b in removed
    ]
    changes.extend(
        FieldChange(
            field=b.title, before=None, after={"start": b.start.isoformat(), "end": b.end.isoformat()}
        )
        for b in buffers + placed
    )
    changes.extend(
        FieldChange(field=f"微启动 · {t.title}", before=None, after=t.micro_starter.model_dump())
        for t in tasks
        if t.id in placed_ids and t.micro_starter
    )
    await deps.approve("确认调整自己的日程", changes, revision)
    deps.store.save(
        [
            *(("task", t.id, t.model_dump(mode="json")) for t in tasks if t.id in placed_ids),
            *(("block", b.id, b.model_dump(mode="json")) for b in buffers + placed),
        ],
        expected=revision,
        remove=[("block", b.id) for b in removed],
    )
    return f"已安排 {len(placed_ids)} 项任务，保留原截止时间。" + (
        " 部分任务仍需调整：" + "、".join(blocked.values()) if blocked else ""
    )
