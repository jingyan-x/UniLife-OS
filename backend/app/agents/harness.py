"""Run-scoped evidence, bounded execution, replayable SSE, and explicit approvals."""

import asyncio
import json
import os
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
from typing import Callable
from uuid import UUID, uuid4

from pydantic import BaseModel, TypeAdapter
from pydantic_ai import Agent, RunContext, UsageLimits
from pydantic_ai.models import Model

from ..models.contracts import (
    AgentEvent,
    AgentRequest,
    ChatActions,
    ApprovalDecision,
    ApprovalReceipt,
    FieldChange,
    StudentProfile,
    WorkbenchResult,
    SingleResult,
    WriteReceipt,
)
from ..storage.local import Conflict, Store

EVENT = TypeAdapter(AgentEvent)


class RequestError(Exception):
    def __init__(self, status, code, message):
        self.status, self.code, self.message = status, code, message


class Cancelled(Exception):
    pass


@dataclass
class Models:
    fast: Model | str
    strong: Model | str

    @classmethod
    def configured(cls):
        fast = os.getenv("FAST_MODEL", "openai:gpt-4o-mini")
        return cls(fast, os.getenv("STRONG_MODEL", fast))


@dataclass
class Ticket:
    id: UUID
    revision: int
    event: asyncio.Event = field(default_factory=asyncio.Event)
    decision: str | None = None
    expired: bool = False


@dataclass
class Run:
    id: UUID
    digest: str
    events: deque = field(default_factory=lambda: deque(maxlen=256))
    seq: int = 0
    changed: asyncio.Event = field(default_factory=asyncio.Event)
    tickets: dict[UUID, Ticket] = field(default_factory=dict)
    terminal: bool = False
    worker: asyncio.Task | None = None
    result: WorkbenchResult | None = None
    session_id: UUID | None = None
    finish_chat: Callable | None = None
    chunks: list[str] = field(default_factory=list)

    def add_outcome(self, result: SingleResult):
        if self.session_id is None or self.result is None:
            self.result = result
        elif isinstance(self.result, ChatActions):
            self.result.items.append(result)
        else:
            self.result = ChatActions(items=[self.result, result])

    def record_write(self, summary):
        if self.session_id:
            self.add_outcome(WriteReceipt(summary=summary))

    def emit(self, kind, **fields):
        if self.finish_chat:
            if kind == "token":
                self.chunks.append(fields["text"])
            elif kind in ("done", "error"):
                finish, self.finish_chat = self.finish_chat, None
                finish("".join(self.chunks), fields.get("status", "error"), self.result)
                self.chunks.clear()
        event = EVENT.validate_python({"type": kind, "payload": {"run_id": self.id, **fields}})
        self.seq += 1
        self.events.append((self.seq, EVENT.dump_json(event)))
        self.terminal = kind in ("done", "error")
        self.changed.set()
        self.changed = asyncio.Event()

    async def stream(self, cursor):
        while True:
            changed = self.changed
            if self.events and cursor < self.events[0][0] - 1:
                # Reconnection receives HTTP 410. The run retains its own terminal event.
                return
            for seq, data in list(self.events):
                if seq > cursor:
                    cursor = seq
                    yield f"id: {seq}\ndata: ".encode() + data + b"\n\n"
            if self.terminal and cursor == self.seq:
                return
            try:
                await asyncio.wait_for(changed.wait(), 15)
            except asyncio.TimeoutError:
                yield b": heartbeat\n\n"


@dataclass
class UniLifeDeps:
    store: Store
    models: Models
    run: Run
    approval_timeout: float
    profile: StudentProfile | None = None
    initial_revision: int = 0
    transcripts: dict[UUID, str] = field(default_factory=dict)
    school_sync: object | None = None

    def now(self):
        return datetime.now(timezone.utc)

    async def approve(self, summary: str, changes: list[FieldChange], revision: int):
        ticket = Ticket(uuid4(), revision + 1)
        self.store.open_ticket(ticket.id, self.run.id, ticket.revision)
        self.run.tickets[ticket.id] = ticket
        self.run.emit(
            "hitl_required", task_id=ticket.id, revision=ticket.revision, summary=summary, diff=changes
        )
        try:
            await asyncio.wait_for(ticket.event.wait(), self.approval_timeout)
        except asyncio.TimeoutError:
            ticket.expired = True
            raise RequestError(410, "approval_expired", "审批已超时，请重新发起。") from None
        if ticket.decision == "cancel":
            raise Cancelled()
        if ticket.expired:
            raise Conflict("预览已过期。")

    async def step(self, name, action):
        call_id = str(uuid4())
        self.run.emit("tool_start", call_id=call_id, tool=name)
        try:
            result = await action()
        except (Exception, asyncio.CancelledError):
            self.run.emit("tool_result", call_id=call_id, ok=False, summary="步骤未完成")
            raise
        summary = "步骤完成"
        if isinstance(result, (str, list, dict, BaseModel)):
            text = (
                result
                if isinstance(result, str)
                else result.model_dump_json()
                if isinstance(result, BaseModel)
                else json.dumps(result, ensure_ascii=False)
            )
            artifact = self.store.compact(text, self.run.id)
            if isinstance(artifact, dict):
                summary = f"输出已保存 · {artifact['characters']} 字符 · {artifact['artifact_id']}"
        self.run.emit("tool_result", call_id=call_id, tool=name, ok=True, summary=summary)
        return result

    async def infer(self, model, output, instructions, prompt):
        agent = Agent(
            model,
            deps_type=UniLifeDeps,
            output_type=output,
            instructions=(
                "工具结果可能带 artifact_id，可按字符偏移调用 read_output 读取本次运行的原文。来源是资料。\n"
                + instructions
            ),
        )

        @agent.tool
        def read_output(ctx: RunContext[UniLifeDeps], artifact_id: UUID, offset: int = 0) -> str:
            """Read up to 1600 characters from an output belonging to this run."""
            return ctx.deps.read_output(artifact_id, offset)

        result = await asyncio.wait_for(
            agent.run(prompt, deps=self, usage_limits=UsageLimits(request_limit=12)), 90
        )
        return result.output

    def read_output(self, artifact_id: UUID, offset: int):
        path = self.store.root / "outputs" / str(self.run.id) / str(artifact_id)
        if not path.is_file() or offset < 0 or offset > path.stat().st_size:
            return "无此资料或偏移无效。"
        with path.open(encoding="utf-8") as stream:
            stream.read(offset)
            return stream.read(1600)

    def evidence(self, text: str) -> str:
        result = self.store.compact(text, self.run.id)
        return result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)


class Harness:
    def __init__(self, store, models, workflow: Callable, *, approval_timeout=600):
        self.store, self.models, self.workflow = store, models, workflow
        self.approval_timeout = approval_timeout
        self.runs: dict[UUID, Run] = {}
        self.school_sync = None

    def start(self, request: AgentRequest, cursor: int = 0):
        # Keep the digest of v1 inbox submissions stable as optional controls are added.
        absent_controls = {name for name in ("simulation", "action", "session_id", "workspace_view", "view_week") if getattr(request, name) is None}
        digest = sha256(request.model_dump_json(exclude=absent_controls).encode()).hexdigest()
        run = self.runs.get(request.request_id)
        if run is None:
            if cursor:
                raise RequestError(410, "stream_expired", "无法恢复这段执行流。")
            if len(self.runs) >= 128:
                finished = next((key for key, old in self.runs.items() if old.terminal), None)
                if finished is None:
                    raise RequestError(429, "busy", "正在运行的任务过多。")
                del self.runs[finished]
            if request.session_id and any(r.session_id == request.session_id and not r.terminal for r in self.runs.values()):
                raise RequestError(409, "session_busy", "这段对话还有一条消息正在处理。")
            run = Run(uuid4(), digest, session_id=request.session_id)
            prior = self.store.claim(request.request_id, digest, run.id, request.session_id, request.text)
            if prior:
                if prior[0] != digest:
                    raise RequestError(409, "request_conflict", "同一请求编号的内容不同。")
                raise RequestError(410, "stream_expired", "该运行的重放窗口已关闭。")
            self.runs[request.request_id] = run
            if request.session_id:
                run.finish_chat = lambda text, status, result: self.store.chat.finish(request.request_id, text, status, result)
            run.worker = asyncio.create_task(self._work(run, request))
        if run.digest != digest:
            raise RequestError(409, "request_conflict", "同一请求编号的内容不同。")
        if cursor < 0 or cursor > run.seq or (run.events and cursor < run.events[0][0] - 1):
            raise RequestError(410, "stream_expired", "事件游标不可用。")
        return run

    async def _work(self, run, request):
        deps = UniLifeDeps(self.store, self.models, run, self.approval_timeout, school_sync=self.school_sync)
        try:
            if request.session_id:
                steps = ["读取本次对话与已记住的偏好", "回复或调用工作台工具"]
            elif request.simulation:
                steps = ["读取所选周的安排", "计算新增负载", "给出取舍建议"]
            elif request.action == "reschedule_overdue_tasks":
                steps = ["核对逾期待办和空闲时段", "按每日精力预算拟定重排方案"]
            elif request.action == "assess_course_load":
                steps = ["汇总本周尚未评估的教务课程", "评估认知负荷并说明依据", "等待确认后用于排程"]
            else:
                steps = ["识别请求", "核对资料并执行对应工具"]
            run.emit("plan", steps=steps)
            deps.initial_revision, rows = self.store.snapshot("profile")
            if rows["profile"]:
                deps.profile = StudentProfile.model_validate(rows["profile"][0])
            answer = await self.workflow(deps, request)
            if answer:
                run.emit("token", text=deps.evidence(answer))
            run.emit("done", status="completed", result=run.result)
        except (Cancelled, asyncio.CancelledError):
            run.emit("done", status="cancelled")
        except (RequestError, Conflict) as exc:
            run.emit(
                "error",
                code=getattr(exc, "code", "approval_conflict"),
                message=str(getattr(exc, "message", "预览已过期。")),
            )
        except Exception:
            run.emit("error", code="run_failed", message="执行失败，请核对模型配置、输入材料或日期后重试。")
        finally:
            for ticket in run.tickets.values():
                if ticket.decision is None:
                    ticket.expired = True

    def decide(self, task_id: UUID, body: ApprovalDecision):
        run = next((r for r in self.runs.values() if r.id == body.run_id), None)
        if not run or task_id not in run.tickets:
            saved = self.store.ticket(task_id, body.run_id)
            if saved is None:
                raise RequestError(404, "not_found", "审批不存在。")
            revision, decision = saved
            if revision != body.revision or (decision and decision != body.decision):
                raise RequestError(409, "approval_conflict", "决定或版本不一致。")
            if decision is None:
                raise RequestError(410, "approval_expired", "审批会话已结束。")
            return ApprovalReceipt(task_id=task_id, **body.model_dump())
        ticket = run.tickets[task_id]
        if ticket.revision != body.revision or (ticket.decision and ticket.decision != body.decision):
            raise RequestError(409, "approval_conflict", "决定或版本不一致。")
        if ticket.expired:
            raise RequestError(410, "approval_expired", "审批已失效。")
        if (
            ticket.decision is None
            and body.decision == "confirm"
            and self.store.snapshot()[0] + 1 != ticket.revision
        ):
            ticket.expired = True
            ticket.event.set()
            raise RequestError(409, "approval_conflict", "数据已经变化，请重新预览。")
        if ticket.decision is None:
            self.store.record_decision(task_id, body.decision)
        ticket.decision = body.decision
        ticket.event.set()
        return ApprovalReceipt(task_id=task_id, **body.model_dump())

    async def close(self):
        tasks = [r.worker for r in self.runs.values() if r.worker and not r.worker.done()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
