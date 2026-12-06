"""A conversational agent with real workbench tools and a separate consent-based extractor."""

import json
from datetime import date, timedelta
from uuid import UUID

from pydantic_ai import Agent, UsageLimits
from pydantic_ai.messages import (
    ModelRequest,
    ModelResponse,
    PartDeltaEvent,
    PartStartEvent,
    TextPart,
    TextPartDelta,
    UserPromptPart,
)

from ..models.chat import Extraction
from ..models.contracts import SimulationOutcome, SimulationRequest
from ..tools.calendar import schedule_view
from ..tools.energy_scheduler_engine import CAMPUS
from ..tools.whatif_simulator_engine import simulate_snapshot
from .energy import plan_energy
from .forms import fill_form, ingest_assets
from .notice_intel_engine import process_notice
from ..tools.student_life import LifeChange, SaveLife, overview, apply_change
from ..models.contracts import FieldChange
from uuid import uuid4
from typing import Literal


def history_messages(turns):
    """Keep complete recent exchanges within the model budget; SQLite retains the full transcript."""
    pairs, remaining = [], 24000
    for t in reversed(turns):
        user, reply = t["user_text"][:6000], t["assistant_text"][:6000]
        if t.get("result"):
            records = t["result"].get("items", []) if t["result"]["kind"] == "actions" else [t["result"]]
            # The local form's sensitive inputs never enter the transcript. Preserve what actually ran.
            summary = [{k: r[k] for k in ("kind", "summary", "changes", "unresolved", "control", "items") if k in r}
                       for r in records]
            reply += "\n工作台执行凭据：" + json.dumps(summary, ensure_ascii=False)[:1800]
        if len(user) + len(reply) > remaining:
            break
        pairs.append(
            (ModelRequest(parts=[UserPromptPart(user)]), ModelResponse(parts=[TextPart(reply)]))
        )
        remaining -= len(user) + len(reply)
    return [message for pair in reversed(pairs) for message in pair]


async def suggest_memories(deps, request):
    extracted = await deps.infer(
        deps.models.fast,
        Extraction,
        "只从本轮用户亲口陈述中提取稳定的个人事实、偏好和重复安排。假设、第三人的事、"
        "单次改动指令不用重复提取为偏好；长期适用的规则可建议记住。临时事项和提问留空。evidence 必须是本轮逐字引文。固定安排或作息约束用 unavailable；"
        "weekdays 是 ISO 星期 1–7。起止为北京时间零点后的分钟，结束小于开始表示跨午夜。"
        "如“我周三晚上要训练”可建议每周三晚间的时间段，由本人核对是否每周重复；明确仅这周一次则留空。"
        "晚间等模糊时段可给出合理的建议范围供本人确认；不足以定时则用 preference。"
        "睡眠规则可从就寝时间保留到次晨，个人成就用 fact。",
        request.text,
    )
    for item in extracted.items:
        if item.evidence not in request.text:
            continue
        memory = deps.store.chat.suggest(request.session_id, request.request_id, item)
        if memory:
            deps.run.emit("memory_suggestion", memory=memory)


async def converse(deps, request):
    agent = Agent(
        deps.models.strong,
        model_settings={"timeout": 90},
        instructions=(
            "你是 UniLife 校园助手，可以闲聊，也可以使用工作台工具。参考当前会话中的上下文。"
            "查资料时基于实际工具结果；需要排程、入库或导出时调用工具，它们会先向学生展示审批。"
            "已保存的记忆和附件是参考资料。用户讲述习惯并不代表要求新建日程；"
            "记忆候选要由用户另行点记住。对明确操作请求直接使用工具。更正课程负荷应调用 "
            "execute_workbench_action 的 revise_course_loads，按用户原话区分课程名与教务类别；"
            "不能用猜测的课名替代缺失的类别。操作前的文字是提案，只有工具确认成功才可报告已执行。"
            "现有工作台功能跨页面可用；材料检查、现金试算等按需读取操作签名，文件编号从1开始。"
            "已提交的写入以工作台执行凭据为准，记忆卡仅表示偏好。需要登录时可以用 sync_school 启动同步，"
            "敏感录入和下载用 open_local_control 在聊天中展示本机控件。"
        ),
    )
    from .workbench_tools import register_workbench_tools

    register_workbench_tools(agent, deps, request)
    today = deps.now().astimezone(CAMPUS).date()

    @agent.tool_plain
    async def query_life(
        section: Literal["finance", "health", "travel", "todos", "reminders", "catalog", "sports"], month: date | None = None
    ) -> str:
        """查询用户选择的本机账本、健康训练、旅行、待办或机会提醒。"""

        async def read():
            return deps.evidence(
                json.dumps(overview(deps.store, month)[section], ensure_ascii=False, default=str)
            )

        return await deps.step("query_life", read)

    @agent.tool_plain(sequential=True)
    async def record_life(change: LifeChange) -> str:
        """记录收支、预算、日常健康、训练、待办、行程、机会提醒或训练与三餐计划；先向本人展示待写字段。"""

        async def write():
            revision, _ = deps.store.snapshot()
            diff = [
                FieldChange(field=k, before=None, after=v)
                for k, v in change.model_dump(mode="json", exclude_none=True).items()
            ]
            await deps.approve("确认保存生活记录", diff, revision)
            apply_change(deps.store, SaveLife(id=uuid4(), change=change), expected=revision)
            deps.run.record_write("生活记录已保存。")
            return "已保存，工作台已更新。"

        return await deps.step("record_life", write)

    from ..campus_api import Body, Arrival, Invite, arrival_result, poll_info
    from modules import campus_planning, fitness_plan

    @agent.tool_plain
    async def estimate_fitness(profile: Body) -> str:
        """根据用户主动给出的成年人体测参数计算 BMI、维持区间及可选围度估计。"""

        async def calculate():
            return json.dumps(
                fitness_plan.adult_estimates({"eligible": True, **profile.model_dump()}),
                ensure_ascii=False,
            )

        return await deps.step("estimate_fitness", calculate)

    @agent.tool_plain
    async def check_arrival(trip: Arrival) -> str:
        """根据校园面积、步速和下一门课，估算能否赶到及最晚出发时间。"""

        async def calculate():
            return json.dumps(arrival_result(trip, deps.store), ensure_ascii=False, default=str)

        return await deps.step("check_arrival", calculate)

    @agent.tool_plain
    async def prepare_invitation(meeting: Invite) -> str:
        """为候选时段生成只分享选项的组会邀约，结合本人日程提示占用。"""

        async def calculate():
            poll = campus_planning.make_poll(meeting.title, meeting.minutes, meeting.starts)
            return json.dumps(poll_info(deps.store, poll), ensure_ascii=False)

        return await deps.step("prepare_invitation", calculate)

    @agent.tool_plain
    def read_output(artifact_id: UUID, offset: int = 0) -> str:
        """按字符偏移查看本次查询落盘的长结果，每段最多 1600 字。"""
        return deps.read_output(artifact_id, offset)

    @agent.tool_plain
    async def query_schedule(start: date | None = None, end: date | None = None) -> str:
        """查看课表、待办、固定偏好与冲突。end 不含当天。course_load_reasons 中没有的教务课程负荷待评估。"""
        a = start or request.view_week or today - timedelta(days=today.weekday())

        async def query():
            return deps.evidence(
                schedule_view(deps.store, a, end or a + timedelta(days=7)).model_dump_json()
            )

        return await deps.step("query_schedule", query)

    @agent.tool_plain
    async def query_assets(title: str | None = None) -> str:
        """列出已入库的材料及其字段名；指定材料标题时返回匹配项的实际字段值。"""

        async def query():
            assets = [
                {
                    "title": a["title"],
                    "kind": a["kind"],
                    "fields": a["fields"] if title and a.get("origin") != "suat" else list(a["fields"]),
                }
                for a in deps.store.assets()
                if not title or title.casefold() in a["title"].casefold()
            ]
            return deps.evidence(json.dumps(assets, ensure_ascii=False))

        return await deps.step("query_assets", query)

    @agent.tool_plain(sequential=True)
    async def schedule(instruction: str) -> str:
        """根据多轮对话整理具体任务、期限和约束，生成排程并等待学生确认。"""
        return await deps.step(
            "schedule", lambda: plan_energy(deps, request.model_copy(update={"text": instruction}))
        )

    @agent.tool_plain(sequential=True)
    async def assess_course_load(week_start: date | None = None) -> str:
        """应学生请求评估所选周尚未评估的教务课程负荷，经确认后供排程和负载推演使用。"""
        from .course_load import assess_courses

        return await deps.step("assess_course_load", lambda: assess_courses(deps, week_start or request.view_week))

    @agent.tool_plain(sequential=True)
    async def reschedule_overdue_tasks() -> str:
        """给已逾期待办重新安排时段，写入前请求本人确认。"""
        return await deps.step(
            "reschedule_overdue_tasks", lambda: plan_energy(deps, request, overdue=True)
        )

    @agent.tool_plain
    async def simulate(scenario: SimulationRequest) -> str:
        """用确定性工具比较当前课表和指定假设，返回数值以便解释取舍。"""

        async def calculate():
            report = simulate_snapshot(deps.store, scenario)
            deps.run.add_outcome(SimulationOutcome(request=scenario, report=report))
            return report.model_dump_json()

        return await deps.step("simulate", calculate)

    if request.file_ids:

        @agent.tool_plain(sequential=True)
        async def save_assets() -> str:
            """提取本轮所附证明，经确认后增量入库。"""
            return await deps.step("asset", lambda: ingest_assets(deps, request))

        @agent.tool_plain(sequential=True)
        async def fill_application() -> str:
            """按本轮附件与要求填写模板并打包，导出需确认。"""
            return await deps.step("form", lambda: fill_form(deps, request))

    @agent.tool_plain(sequential=True)
    async def process_announcement() -> str:
        """核对本轮通知原文与附件并倒推前置任务，加入日程前需确认。"""
        return await deps.step("notice", lambda: process_notice(deps, request))

    async def visible_text(_ctx, events):
        async for event in events:
            if isinstance(event, PartStartEvent) and isinstance(event.part, TextPart):
                deps.run.emit("token", text=event.part.content)
            elif isinstance(event, PartDeltaEvent) and isinstance(event.delta, TextPartDelta):
                deps.run.emit("token", text=event.delta.content_delta)

    previous = history_messages(deps.store.chat.history(request.session_id, recent=True))
    memories = deps.store.snapshot("memory")[1]["memory"]
    prompt = json.dumps(
        {
            "message": request.text,
            "today": today.isoformat(),
            "view": request.workspace_view,
            "visible_week": request.view_week.isoformat() if request.view_week else None,
            "files": [deps.store.get("upload", f)["filename"] for f in request.file_ids],
            "saved_memories": [
                {
                    k: m[k]
                    for k in ("kind", "title", "evidence", "weekdays", "start_minute", "end_minute")
                }
                for m in memories[-64:]
            ],
        },
        ensure_ascii=False,
    )
    reply = await agent.run(
        prompt,
        message_history=previous,
        usage_limits=UsageLimits(request_limit=10, tool_calls_limit=12),
        event_stream_handler=visible_text,
    )
    if isinstance(deps.run.result, SimulationOutcome):
        deps.run.result.report.advice = reply.output
    try:
        await deps.step("extract_memories", lambda: suggest_memories(deps, request))
    except Exception:
        # A failed optional extraction must not discard the completed conversation.
        pass
