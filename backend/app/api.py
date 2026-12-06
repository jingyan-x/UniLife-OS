from datetime import date
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, File, Query, Request, UploadFile
from fastapi.responses import FileResponse

from .agents.harness import RequestError
from .storage.local import Conflict
from .agents.whatif import simulate
from .models.contracts import (
    AssetPage,
    Contract,
    EnergyTask,
    NoticeIntel,
    ScheduleBlock,
    ScheduleView,
    SimulationRequest,
    StudentProfile,
    UploadReceipt,
    WhatIfSimulationResult,
)
from .tools.documents import MAX_BYTES, validate_upload
from .tools.calendar import schedule_view
from .models.chat import Memory, MemoryDecision
from .tools.whatif_simulator_engine import simulate_snapshot

router = APIRouter(prefix="/api")


@router.put("/profile", response_model=StudentProfile)
def profile(value: StudentProfile, request: Request):
    request.app.state.harness.store.save([("profile", "me", value.model_dump(mode="json"))])
    return value


@router.get("/profile", response_model=StudentProfile)
def get_profile(request: Request):
    return request.app.state.harness.store.get("profile", "me")


@router.post("/upload", response_model=UploadReceipt, status_code=201)
async def upload(request: Request, file: UploadFile = File()):
    store = request.app.state.harness.store
    name = Path((file.filename or "").replace("\\", "/")).name
    try:
        content = await file.read(MAX_BYTES + 1)
    finally:
        await file.close()
    mime = validate_upload(name, content)
    key = uuid4()
    receipt = UploadReceipt(file_id=key, filename=name, media_type=mime, size_bytes=len(content))
    path = store.directory("uploads") / str(key)
    try:
        path.write_bytes(content)
        store.save([("upload", key, receipt.model_dump(mode="json"))])
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return receipt


@router.get("/assets", response_model=AssetPage)
def assets(request: Request, cursor: UUID | None = None, limit: int = Query(50, ge=1, le=100)):
    rows = [
        row for row in request.app.state.harness.store.assets() if cursor is None or row["id"] > str(cursor)
    ]
    return AssetPage(items=rows[:limit], next_cursor=rows[limit - 1]["id"] if len(rows) > limit else None)


class NoticePage(Contract):
    archived_count: int
    items: list[NoticeIntel]
    next_cursor: str | None


@router.get("/notices", response_model=NoticePage)
def notices(
    request: Request,
    cursor: UUID | None = None,
    limit: int = Query(50, ge=1, le=100),
    is_relevant: bool = True,
):
    _, data = request.app.state.harness.store.snapshot("notice")
    rows = [
        r
        for r in data["notice"]
        if r["is_relevant"] == is_relevant and (cursor is None or r["id"] > str(cursor))
    ]
    return NoticePage(
        archived_count=sum(not r["is_relevant"] for r in data["notice"]),
        items=rows[:limit],
        next_cursor=rows[limit - 1]["id"] if len(rows) > limit else None,
    )


@router.put("/schedule/blocks/{block_id}", response_model=ScheduleBlock)
def fixed_block(block_id: UUID, value: ScheduleBlock, request: Request):
    return save_fixed_block(request.app.state.harness.store, block_id, value)


def save_fixed_block(store, block_id, value, expected=None):
    if value.id != block_id or value.kind not in ("class", "exam") or value.task_id or value.school or value.term_start:
        raise RequestError(422, "invalid_block", "这里只接收学生明确录入的课程或考试。")
    revision, state = store.snapshot("block")
    if expected is not None and revision != expected:
        raise Conflict("课表已变化。")
    if any(b["id"] == str(block_id) and (b["kind"] not in ("class", "exam") or b.get("school")) for b in state["block"]):
        raise RequestError(409, "block_conflict", "该编号属于已有的任务或教务安排。")
    store.save([("block", block_id, value.model_dump(mode="json"))], expected=revision)
    return value


@router.get("/schedule", response_model=ScheduleView)
def schedule(start: date, end: date, request: Request):
    return schedule_view(request.app.state.harness.store, start, end)


@router.post("/chat/sessions", status_code=201)
def new_session(request: Request):
    return request.app.state.harness.store.chat.create()


@router.get("/chat/sessions")
def sessions(request: Request):
    return request.app.state.harness.store.chat.sessions()


@router.get("/chat/sessions/{session_id}")
def history(session_id: UUID, request: Request):
    harness = request.app.state.harness
    history = harness.store.chat.history(session_id)
    for turn in history["turns"]:
        live = harness.runs.get(UUID(turn["request_id"]))
        if turn["status"] == "running" and (not live or live.terminal):
            turn["status"] = "interrupted"
    return history


@router.get("/chat/memories", response_model=list[Memory])
def saved_memories(request: Request):
    return request.app.state.harness.store.snapshot("memory")[1]["memory"]


@router.put("/chat/memories/{key}", response_model=Memory)
def decide_memory(key: UUID, value: MemoryDecision, request: Request):
    return request.app.state.harness.store.chat.decide(key, value.decision)


@router.get("/exports/{export_id}")
def download(export_id: UUID, request: Request):
    store = request.app.state.harness.store
    receipt = store.get("export", export_id)
    return FileResponse(
        store.root / "exports" / str(export_id), filename=receipt["filename"], media_type="application/zip"
    )


class Completion(Contract):
    completed: bool


@router.put("/tasks/{task_id}/completion", response_model=EnergyTask)
def completion(task_id: UUID, change: Completion, request: Request):
    store = request.app.state.harness.store
    revision, rows = store.snapshot("task")
    task = next((t for t in rows["task"] if t["id"] == str(task_id)), None)
    if not task:
        raise KeyError("task")
    task["completed"] = change.completed
    store.save([("task", task_id, task)], expected=revision)
    return task


@router.post("/simulate", response_model=WhatIfSimulationResult)
async def simulate_week(value: SimulationRequest, request: Request, include_advice: bool = True):
    h = request.app.state.harness
    if not include_advice:
        return simulate_snapshot(h.store, value)
    return await simulate(h.store, h.models, value)
