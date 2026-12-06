"""Additional workbench actions available from any chat. Load parameter schemas on demand."""

import asyncio
import json
from datetime import date
from io import BytesIO
from typing import Any, Literal
from uuid import UUID, uuid4

from fastapi import UploadFile
from fastapi.encoders import jsonable_encoder
from pydantic import AwareDatetime, Field, ValidationError
from pydantic_ai import ModelRetry

from .. import campus_api as campus
from ..api import save_fixed_block
from ..models.contracts import (
    Contract,
    ControlOutcome,
    FieldChange,
    Load,
    LocalControl,
    ScheduleBlock,
    StudentProfile,
    SubmissionReport,
    Text,
)
from ..tools import student_life as life
from ..tools.documents import uploaded
from ..tools.suat_edu.academic import Selection
from .course_load import LoadEdit, revise_course_loads
from .harness import RequestError


class LoadEdits(Contract):
    changes: list[LoadEdit] = Field(min_length=1, max_length=80)
    week_start: date | None = None


class ProfilePatch(Contract):
    college: Text | None = None
    major: Text | None = None
    grade: Text | None = None
    goals: list[Text] | None = None
    daily_energy_budget: int | None = Field(None, ge=0)


class FixedPeriod(Contract):
    id: UUID | None = None
    title: Text | None = None
    kind: Literal["class", "exam"] | None = None
    start: AwareDatetime | None = None
    end: AwareDatetime | None = None
    cognitive_load: Load | None = None
    credits: float | None = Field(None, ge=0, le=40)


class Attachment(Contract):
    index: int = Field(ge=1, le=8, description="本轮附件编号，从 1 开始")


class FileCheck(Contract):
    main: list[int] = Field(min_length=1, max_length=8)
    support: list[int] = Field(default_factory=list, max_length=8)
    template: str = "单份 PDF"
    rules: list[campus.Rule] | None = Field(None, max_length=campus.preflight.MAX_RULES)
    scan: bool = True
    body_start: int | None = None
    body_end: int | None = None


class NoticeQuery(Contract):
    relevant: bool = True


class MemoryEdit(Contract):
    id: UUID
    decision: Literal["remember", "ignore", "undo"]


Action = Literal[
    "revise_course_loads",
    "update_profile",
    "save_fixed_period",
    "query_notices",
    "cash_plan",
    "fit_commitment",
    "meeting_replies",
    "recheck_notice",
    "import_ledger",
    "extract_requirements",
    "draft_submission_rules",
    "check_submission",
    "campus_options",
    "sync_school",
    "list_memories",
    "update_memory",
    "query_profile",
    "model_status",
]
CATALOG = {
    "revise_course_loads": (LoadEdits, "按本人指定课程或教务类别更正负荷；简称只匹配唯一课程"),
    "update_profile": (ProfilePatch, "更改学院、专业、年级、目标或每日精力预算"),
    "save_fixed_period": (FixedPeriod, "新增手工课程或考试；修改已有时段须使用查询得到的 id"),
    "query_notices": (NoticeQuery, "查看相关或已归档通知及前置任务"),
    "cash_plan": (campus.CashPlan, "按余额、账单和预计收入试算生活费"),
    "fit_commitment": (campus.Fit, "检查能否在截止前接下一项任务"),
    "meeting_replies": (campus.ResponseCodes, "读取小组邀请码，生成自己的回填码，或汇总各人回复"),
    "recheck_notice": (campus.Watch, "复查已收藏机会的公开来源并更新指纹"),
    "import_ledger": (Attachment, "从本轮 CSV 附件导入流水并去重"),
    "extract_requirements": (Attachment, "在本机提取老师发来的截图或 PDF 要求"),
    "draft_submission_rules": (campus.Requirements, "从要求原文生成带引文的检查规则"),
    "check_submission": (FileCheck, "按模板或自定规则检查本轮附件、页数、姓名和学号泄露"),
    "campus_options": (Contract, "查询可用校区、路线跨度及材料检查模板和规则类型"),
    "sync_school": (Selection, "按用户选择启动教务课表、考试或成绩同步，使用默认浏览器本人登录"),
    "list_memories": (Contract, "查询本人已保存的记忆与当前会话待处理的候选"),
    "update_memory": (MemoryEdit, "按实际记忆 ID 记住、忽略候选或撤销已保存的记忆"),
    "query_profile": (Contract, "查询年级、专业、学院、目标和精力预算"),
    "model_status": (Contract, "查询当前生效的快模型与对话模型名称"),
}


def register_workbench_tools(agent, deps, request):
    store = deps.store

    @agent.tool_plain
    def describe_workbench_action(action: Action) -> str:
        """按需查看某项工作台操作的用途和参数，随后可调用 execute_workbench_action。"""
        model, description = CATALOG[action]
        return json.dumps(
            {"description": description, "parameters": model.model_json_schema()}, ensure_ascii=False
        )

    def attachment(index):
        if not 1 <= index <= len(request.file_ids):
            raise ModelRetry("请使用本轮真实附件的编号，从 1 开始；缺文件时请用户上传。")
        return uploaded(store, request.file_ids[index - 1])

    @agent.tool_plain(sequential=True)
    async def open_local_control(control: LocalControl, month: date | None = None) -> str:
        """在聊天中展示本机控件：模型和密钥、个人资料、教务登录同步、查看成绩考试、材料检查、账本导入及 CSV/ICS 下载。密钥及学校登录信息只在控件中输入。"""

        async def present():
            deps.run.add_outcome(ControlOutcome(control=control, month=month))
            return "已准备本机操作卡，学生可在聊天内继续。打开卡片不表示操作已完成。"

        return await deps.step("open_local_control", present)

    async def run_action(action, args):
        if action == "query_profile":
            return (
                deps.profile.model_dump(
                    include={"grade", "major", "college", "goals", "daily_energy_budget"}
                )
                if deps.profile
                else {}
            )
        if action == "model_status":

            def name(model):
                return model if isinstance(model, str) else model.model_name

            return {"fast": name(deps.models.fast), "strong": name(deps.models.strong)}
        if action in ("list_memories", "update_memory"):
            rev, rows = store.snapshot("memory")
            pending = store.chat.history(request.session_id)["memories"]
            memories = {str(m["id"]): m for m in rows["memory"]}
            memories.update(
                {str(m.id): m.model_dump(mode="json") for m in pending if m.status == "pending"}
            )
            if action == "list_memories":
                return [{k: m[k] for k in ("id", "title", "status")} for m in memories.values()]
            item = memories.get(str(args.id))
            if not item:
                raise ModelRetry("请先查询记忆，选择实际返回的 ID。")
            await deps.approve(
                "更新这条个人记忆？",
                [
                    FieldChange(
                        field=item["title"],
                        before=item["status"],
                        after={"remember": "记住", "ignore": "忽略", "undo": "撤销"}[args.decision],
                    )
                ],
                rev,
            )
            status = store.chat.decide(args.id, args.decision, expected=rev).status
            deps.run.record_write("已更新记忆：" + item["title"])
            return status
        if action == "sync_school":
            if deps.school_sync is None:
                raise ModelRetry("教务服务未就绪。")
            rev, _ = store.snapshot()
            labels = {"timetable": "课表", "exams": "考试", "grades": "成绩"}
            await deps.approve(
                "启动本人教务同步？",
                [FieldChange(field="读取范围", before=None, after=[labels[k] for k in args.resources])],
                rev,
            )
            job = deps.school_sync.start(None, args.resources)
            deps.run.add_outcome(ControlOutcome(control="school_sync"))
            return {
                "state": job.state,
                "message": "同步已启动；在本机浏览器完成登录，并在聊天操作卡查看同步结果。",
            }
        if action == "revise_course_loads":
            return await revise_course_loads(deps, args.week_start or request.view_week, args.changes)
        if action == "cash_plan":
            return campus.cash_result(args, store)
        if action == "fit_commitment":
            return campus.fit_result(args, store)
        if action == "meeting_replies":
            return campus.reply_result(args, store)
        if action == "campus_options":
            return campus.campus_options()
        if action == "query_notices":
            return [
                r for r in store.snapshot("notice")[1]["notice"] if r["is_relevant"] == args.relevant
            ]
        if action == "draft_submission_rules":
            return await campus.draft_rules(args.text, deps.models.fast)
        if action == "extract_requirements":
            info, raw = attachment(args.index)
            return await asyncio.to_thread(
                campus.checked, campus.documents.extract_requirements, info["filename"], raw
            )
        if action == "check_submission":
            ids = args.main + args.support
            if len(ids) != len(set(ids)):
                raise ModelRetry("同一份附件只能分到一个材料组。")
            if any(not 1 <= i <= len(request.file_ids) for i in ids):
                raise ModelRetry("请使用本轮真实附件编号，从 1 开始。")
            if (
                sum(store.get("upload", request.file_ids[i - 1]).get("size_bytes", 0) for i in ids)
                > 80 * 1024**2
            ):
                raise ModelRetry("材料合计超过 80 MiB，请分批检查。")
            rules = (
                [r.model_dump() for r in args.rules]
                if args.rules is not None
                else campus.preflight.TEMPLATES.get(args.template)
            )
            if rules is None:
                raise ModelRetry("未知模板；使用 campus_options 获取模板名。")

            def files(indices):
                return [
                    UploadFile(BytesIO(raw), filename=info["filename"])
                    for info, raw in (attachment(i) for i in indices)
                ]

            profile = deps.profile
            checks = await campus.check_files(
                json.dumps(jsonable_encoder(rules), ensure_ascii=False),
                files(args.main),
                files(args.support),
                args.scan,
                profile.name or "" if profile else "",
                profile.student_id or "" if profile else "",
                args.body_start,
                args.body_end,
            )
            report = SubmissionReport(checks=jsonable_encoder(checks))
            deps.run.add_outcome(report)
            return [{"rule": c.rule, "status": c.status} for c in report.checks]
        if action == "recheck_notice":
            rev, _ = store.snapshot()
            await deps.approve(
                "访问已保存的公开来源并更新该提醒？",
                [FieldChange(field="提醒", before=None, after=args.uid)],
                rev,
            )
            result = await asyncio.to_thread(campus.recheck_result, args, store, rev)
            deps.run.record_write(result["note"])
            return result
        if action == "import_ledger":
            info, raw = attachment(args.index)
            if not info["filename"].lower().endswith(".csv"):
                raise ModelRetry("请选择 CSV 流水文件。")
            entries = campus.checked(life.finance.read_ledger_csv, raw)
            rev, _ = store.snapshot()
            await deps.approve(
                f"从 {info['filename']} 导入 {len(entries)} 条候选流水？",
                [FieldChange(field="本地预览", before=None, after=entries[:5])],
                rev,
            )
            with life.business_data(store, expected=rev):
                added, skipped = life.finance.import_ledger_csv(raw)
            deps.run.record_write(f"账本已导入 {added} 条流水，跳过 {skipped} 条。")
            return {"已导入": added, "已跳过": skipped}
        if action == "update_profile":
            rev, rows = store.snapshot("profile")
            old = next(iter(rows["profile"]), {})
            patch = args.model_dump(exclude_none=True)
            if not patch:
                raise ModelRetry("请提供需要更改的资料字段。")
            new = StudentProfile.model_validate({"id": uuid4(), "goals": [], **old, **patch})
            diff = [FieldChange(field=k, before=old.get(k), after=v) for k, v in patch.items()]
            await deps.approve("保存个人资料修改？", diff, rev)
            store.save([("profile", "me", new.model_dump(mode="json"))], expected=rev)
            deps.profile = new
            deps.run.record_write("个人资料已保存。")
            return "个人资料已保存。"
        if action == "save_fixed_period":
            rev, rows = store.snapshot("block")
            old = next((r for r in rows["block"] if r["id"] == str(args.id)), None)
            if args.id and (not old or old.get("school") or old.get("kind") not in ("class", "exam")):
                raise ModelRetry("只能编辑已存在的手工课程或考试，请先查询实际时段。")
            patch = args.model_dump(mode="json", exclude_unset=True, exclude={"id"})
            value = ScheduleBlock.model_validate(
                {"id": uuid4(), "kind": "class", **(old or {}), **patch}
            )
            diff = [FieldChange(field=k, before=(old or {}).get(k), after=v) for k, v in patch.items()]
            if not diff:
                raise ModelRetry("请提供需要保存的时段或改动。")
            await deps.approve(f"保存「{value.title}」的手工时段？", diff, rev)
            saved = save_fixed_block(store, value.id, value, expected=rev)
            deps.run.record_write(f"已写入课表：{saved.title}。")
            return saved.model_dump(mode="json")
        raise ValueError("Unknown workbench action")

    @agent.tool_plain(sequential=True)
    async def execute_workbench_action(action: Action, arguments: dict[str, Any]) -> str:
        """执行工作台操作。参数不确定时先用 describe_workbench_action。以实际回执报告哪些项目成功、哪些仍需补充。"""

        async def execute():
            try:
                args = CATALOG[action][0].model_validate(arguments)
                result = await run_action(action, args)
            except ValidationError as exc:
                fields = [".".join(map(str, e["loc"])) for e in exc.errors(include_input=False)]
                raise ModelRetry("请核对必填字段或格式：" + "、".join(fields)) from exc
            except RequestError as exc:
                if exc.status != 422:
                    raise
                raise ModelRetry(exc.message) from exc
            return deps.evidence(
                result
                if isinstance(result, str)
                else json.dumps(jsonable_encoder(result), ensure_ascii=False)
            )

        return await deps.step(action, execute)
