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
        if b.get("school") == school and b.get("term_start") == str(term.start)
    }
    if any(b["id"] in blocks and b["id"] not in old for b in rows["block"]):
        raise Conflict("课程编号与其他来源的记录重叠。")
    added, removed = blocks.keys() - old.keys(), old.keys() - blocks.keys()
    changed = {k for k in blocks.keys() & old.keys() if blocks[k].model_dump(mode="json") != old[k]}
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
        records = [("block", k, blocks[k].model_dump(mode="json")) for k in added | changed]
        config = {"school": school, "term": term.model_dump(mode="json")}
        if config not in rows["school_config"]:
            records.append(("school_config", school, config))
        if records or removed:
            store.save(records, expected=revision, remove=[("block", k) for k in removed])
    return preview


class SyncStatus(Contract):
    id: UUID = Field(default_factory=uuid4)
    state: Literal["waiting", "reading", "needs_times", "review", "done", "cancelled", "failed"] = (
        "waiting"
    )
    term: Term
    missing: list[int] = Field(default_factory=list)
    changes: Changes | None = None
    error: str | None = None


class Operation:
    def __init__(self, term):
        self.status = SyncStatus(term=term)
        self.cancelled, self.connected = Event(), Event()
        self.payload = None
        self.blocks = {}
        self.expires = None

    def clear(self):
        self.cancelled.set()
        self.payload = None
        self.blocks.clear()


class SchoolSync:
    def __init__(self, store, adapter: SchoolAdapter):
        self.store, self.adapter = store, adapter
        self.current: Operation | None = None
        self.tasks = set()

    def status(self):
        job = self.current
        if (
            job
            and job.expires
            and datetime.now(timezone.utc) >= job.expires
            and job.status.state in ("needs_times", "review")
        ):
            job.status.state, job.status.error = "failed", "预览已过期，请重新同步。"
            job.clear()
        if job and job.status.state == "waiting" and job.connected.is_set():
            job.status.state = "reading"
        return job.status if job else None

    def start(self, term):
        state = self.status()
        if state and state.state in ("waiting", "reading", "needs_times", "review"):
            raise RequestError(409, "sync_busy", "已有同步正在进行。")
        self.current = job = Operation(term)
        task = asyncio.create_task(self._receive(job))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return job.status

    async def _receive(self, job):
        try:
            payload = await asyncio.to_thread(self.adapter.capture, job.cancelled, job.connected)
            if job.cancelled.is_set():
                return
            job.payload = payload
            job.expires = datetime.now(timezone.utc) + timedelta(minutes=15)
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
        job.status.state = "done"
        job.status.error = None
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
