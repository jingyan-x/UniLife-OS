"""One local browser handoff at a time; reconcile only blocks owned by this school and term."""

import asyncio
from datetime import datetime, timedelta, timezone
from threading import Event
from typing import Literal
from uuid import UUID, uuid4

from pydantic import Field

from ...agents.harness import RequestError
from ...models.contracts import Contract
from ...storage.local import Conflict
from .adapter import MissingPeriods, SchoolAdapter, Term
from .browser import BrowserTable, BrowserConnection
from .academic import projection


class Changes(Contract):
    revision: int
    added: int
    updated: int
    removed: int
    total: int
    removed_examples: list[str]


def reconcile(store, school, term, blocks, *, apply, expected=None):
    if not blocks:
        raise ValueError("未读到课程，原有课表已保留。")
    revision, rows = store.snapshot("block", "school_config")
    if expected is not None and expected != revision:
        raise Conflict("预览后本地日程已变化。")
    old = {
        b["id"]: b
        for b in rows["block"]
        if b.get("school") == school
        and b.get("kind") == "class"
        and b.get("term_start") == str(term.start)
    }
    if any(b["id"] in blocks and b["id"] not in old for b in rows["block"]):
        raise Conflict("课程编号与其他来源的记录重叠。")
    added, removed = blocks.keys() - old.keys(), old.keys() - blocks.keys()
    known_types = {b["course_id"]: b["course_type"] for b in old.values() if b.get("course_type")}
    proposed = {}
    for key, block in blocks.items():
        row = block.model_dump(mode="json")
        if not row["course_type"]:
            if row["course_id"] in known_types:
                row["course_type"] = known_types[row["course_id"]]
            else:
                row.pop("course_type")
        proposed[key] = row
    changed = {k for k in blocks.keys() & old.keys() if proposed[k] != old[k]}
    preview = Changes(
        revision=revision,
        added=len(added),
        updated=len(changed),
        removed=len(removed),
        total=len(blocks),
        removed_examples=[
            f"{old[k]['title']} · {old[k]['start'][:16].replace('T', ' ')}" for k in sorted(removed)[:6]
        ],
    )
    if apply:
        records = [("block", k, proposed[k]) for k in added | changed]
        config = {"school": school, "term": term.model_dump(mode="json")}
        if config not in rows["school_config"]:
            records.append(("school_config", school, config))
        if records or removed:
            store.save(records, expected=revision, remove=[("block", k) for k in removed])
    return preview


class SyncStatus(Contract):
    extension_version: str | None = None
    source: Literal["browser", "file"] = "browser"
    id: UUID = Field(default_factory=uuid4)
    state: Literal[
        "waiting", "reading", "needs_term", "needs_times", "review", "done", "cancelled", "failed"
    ] = "waiting"
    term: Term | None
    observed_start: str | None = None
    resources: list[str] = Field(default_factory=lambda: ["timetable"])
    academic: dict | None = None
    skipped: list[str] = Field(default_factory=list)
    missing: list[int] = Field(default_factory=list)
    changes: Changes | None = None
    error: str | None = None


class Operation:
    def __init__(self, term, resources):
        self.status = SyncStatus(term=term, resources=list(resources))
        self.academic = None
        self.cancelled, self.connected = Event(), BrowserConnection()
        self.payload = None
        self.blocks = {}
        self.expires = None

    def clear(self):
        self.cancelled.set()
        self.payload = None
        self.blocks.clear()
        self.academic = None


class SchoolSync:
    def __init__(self, store, adapter: SchoolAdapter):
        self.store, self.adapter = store, adapter
        self.current: Operation | None = None
        self.tasks = set()

    def status(self):
        job = self.current
        if job and job.connected.version:
            job.status.extension_version = job.connected.version
        if (
            job
            and job.expires
            and datetime.now(timezone.utc) >= job.expires
            and job.status.state in ("needs_term", "needs_times", "review")
        ):
            job.status.state, job.status.error = "failed", "预览已过期，请重新同步。"
            job.clear()
        if job and job.status.state == "waiting" and job.connected.is_set():
            job.status.state = "reading"
        return job.status if job else None

    def start(self, term, resources=("timetable",), file=None):
        state = self.status()
        if state and state.state in ("waiting", "reading", "needs_term", "needs_times", "review"):
            raise RequestError(409, "sync_busy", "已有同步正在进行。")
        self.current = job = Operation(term, resources)
        if file is not None:
            job.status.source = "file"
        task = asyncio.create_task(self._receive(job, file))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return job.status

    async def _receive(self, job, file=None):
        try:
            if file is not None:
                payload = file
            elif job.status.term is None:
                payload = await asyncio.to_thread(
                    self.adapter.capture,
                    job.cancelled,
                    job.connected,
                    automatic=True,
                    resources=job.status.resources,
                )
            else:
                payload = await asyncio.to_thread(self.adapter.capture, job.cancelled, job.connected)
            if job.cancelled.is_set():
                return
            table = payload if isinstance(payload, BrowserTable) else BrowserTable(payload, None)
            job.payload = table.csv
            job.academic = table
            job.status.skipped = list(table.skipped)
            job.status.observed_start = table.first_monday
            job.expires = datetime.now(timezone.utc) + timedelta(minutes=15)
            if not table.csv:
                self.finish(job)
                return
            if job.status.term is None:
                try:
                    saved = self.store.get("school_config", self.adapter.school)["term"]
                except KeyError:
                    saved = None
                job.status.term = self.adapter.infer_term(table, saved)
            if not job.status.term or (
                table.first_monday and str(job.status.term.start) != table.first_monday
            ):
                job.status.state = "needs_term"
                return
            self.prepare(job)
        except Exception as exc:
            if not job.cancelled.is_set():
                job.status.state = "failed"
                job.status.error = (
                    str(exc) if isinstance(exc, ValueError) else "本机同步未完成，请重试。"
                )
                job.clear()

    def prepare(self, job):
        try:
            job.blocks = self.adapter.blocks(job.payload, job.status.term)
        except MissingPeriods as exc:
            job.status.state, job.status.missing = "needs_times", exc.periods
            return
        job.status.missing = []
        job.status.changes = reconcile(
            self.store, self.adapter.school, job.status.term, job.blocks, apply=False
        )
        if job.status.changes.removed:
            job.status.state = "review"
        else:
            self.commit(job)

    def commit(self, job):
        try:
            job.status.changes = reconcile(
                self.store,
                self.adapter.school,
                job.status.term,
                job.blocks,
                apply=True,
                expected=job.status.changes.revision,
            )
        except Conflict:
            job.status.changes = reconcile(
                self.store, self.adapter.school, job.status.term, job.blocks, apply=False
            )
            job.status.state, job.status.error = "review", "预览后日程有变化，请核对最新差异。"
            return
        self.finish(job)

    def finish(self, job):
        table = job.academic
        if table and any(s in job.status.resources for s in ("exams", "grades")):
            try:
                job.status.academic = projection(self.store, table.exams, table.grades)
            except Exception:
                job.status.state = "failed"
                job.status.error = (
                    "课表已保存；" if job.status.changes else ""
                ) + "考试或成绩未能写入，请重新导入。"
                job.clear()
                return
        job.status.state = "failed" if set(job.status.skipped) == set(job.status.resources) else "done"
        job.status.error = (
            "本次没有读到所选服务。请在学校门户打开相应页面后重试。"
            if job.status.state == "failed"
            else None
        )
        job.clear()

    def get(self, key, states):
        state = self.status()
        if not state or state.id != key or state.state not in states:
            raise RequestError(409, "sync_changed", "同步状态已变化，请刷新查看。")
        return self.current

    async def close(self):
        if self.current:
            self.current.clear()
        await asyncio.gather(*list(self.tasks), return_exceptions=True)
