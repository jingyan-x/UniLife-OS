import io
from pathlib import Path
import sys
from uuid import UUID
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import APIRouter, Request, Response

from ...agents.harness import RequestError
from .adapter import Term
from .sync import SyncStatus

router = APIRouter(prefix="/api/schools/suat")


@router.get("/extension.zip")
def extension():
    root = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[4]
    folder = root / "integrations" / "suat"
    buffer = io.BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        for name in ("manifest.json", "connect.js", "timetable.js", "export.js", "sync-worker.js"):
            archive.write(folder / name, name)
    return Response(
        buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="unilife-suat-extension.zip"'},
    )


@router.get("/timetable")
async def current(request: Request):
    sync = request.app.state.school_sync
    try:
        term = sync.store.get("school_config", sync.adapter.school)["term"]
    except KeyError:
        term = None
    return {"job": sync.status(), "last_term": term}


@router.post("/timetable", response_model=SyncStatus, status_code=202)
async def start(term: Term, request: Request):
    return request.app.state.school_sync.start(term)


@router.post("/timetable/{key}/times", response_model=SyncStatus)
async def times(key: UUID, term: Term, request: Request):
    sync = request.app.state.school_sync
    job = sync.get(key, {"needs_times"})
    if (job.status.term.start, job.status.term.weeks) != (term.start, term.weeks):
        raise RequestError(422, "term_changed", "请重新开始同步以切换学期。")
    job.status.term = term
    try:
        sync.prepare(job)
    except ValueError as exc:
        raise RequestError(422, "invalid_timetable", str(exc)) from exc
    return job.status


@router.post("/timetable/{key}/confirm", response_model=SyncStatus)
async def confirm(key: UUID, request: Request, revision: int):
    sync = request.app.state.school_sync
    job = sync.get(key, {"review", "done"})
    if job.status.state == "review" and job.status.changes.revision == revision:
        sync.commit(job)
    return job.status


@router.post("/timetable/{key}/cancel", response_model=SyncStatus)
async def cancel(key: UUID, request: Request):
    job = request.app.state.school_sync.get(
        key, {"waiting", "reading", "needs_times", "review", "cancelled"}
    )
    job.clear()
    job.status.state = "cancelled"
    return job.status
