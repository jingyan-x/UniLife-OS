import io
from pathlib import Path
import sys
from uuid import UUID
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import APIRouter, Request, Response

from ...agents.harness import RequestError
from .adapter import Term
from .academic import Selection, Exam, Grade
from typing import Literal
from .browser import BrowserTable
from ...models.contracts import Contract
from pydantic import Field
from datetime import date
from .sync import SyncStatus

router = APIRouter(prefix="/api/schools/suat")


@router.get("/extension.zip")
def extension():
    root = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[4]
    folder = root / "integrations" / "suat"
    buffer = io.BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        for name in (
            "manifest.json",
            "connect.js",
            "timetable.js",
            "export.js",
            "sync-worker.js",
            "portal.js",
        ):
            archive.write(folder / name, name)
    return Response(
        buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="unilife-suat-1.4.1.zip"'},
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


@router.post("/timetable/auto", response_model=SyncStatus, status_code=202)
async def auto_start(request: Request, selection: Selection | None = None):
    return request.app.state.school_sync.start(None, (selection or Selection()).resources)


@router.get("/records")
def academic_records(request: Request):
    _, data = request.app.state.harness.store.snapshot("school_exam", "school_grade")
    return {
        "exams": sorted(data["school_exam"], key=lambda r: (r["day"], r["start"])),
        "grades": sorted(data["school_grade"], key=lambda r: (r["term"], r["course"]), reverse=True),
    }


class LocalTable(Contract):
    csv: str = Field(min_length=1, max_length=4 * 1024 * 1024)
    first_monday: date | None = None
    term: Term | None = None


@router.post("/timetable/file", response_model=SyncStatus, status_code=202)
async def local_table(value: LocalTable, request: Request):
    payload = value.csv.encode()
    if len(payload) > 4 * 1024 * 1024:
        raise RequestError(413, "too_large", "课表超过 4 MiB。")
    return request.app.state.school_sync.start(
        value.term, file=BrowserTable(payload, str(value.first_monday) if value.first_monday else None)
    )


class LocalAcademic(Contract):
    resource: Literal["exams", "grades"]
    rows: list[dict] = Field(min_length=1, max_length=3000)


@router.post("/timetable/academic-file", response_model=SyncStatus, status_code=202)
async def academic_file(value: LocalAcademic, request: Request):
    model = Exam if value.resource == "exams" else Grade
    try:
        rows = tuple(model.model_validate(row) for row in value.rows)
    except ValueError as exc:
        raise RequestError(422, "academic_format", "考试或成绩字段格式有误，请核对源表。") from exc
    table = BrowserTable(b"", None, **{value.resource: rows})
    return request.app.state.school_sync.start(None, (value.resource,), file=table)


@router.post("/timetable/{key}/times", response_model=SyncStatus)
async def times(key: UUID, term: Term, request: Request):
    sync = request.app.state.school_sync
    job = sync.get(key, {"needs_times", "needs_term"})
    if job.status.state == "needs_times" and (job.status.term.start, job.status.term.weeks) != (
        term.start,
        term.weeks,
    ):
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
        key, {"waiting", "reading", "needs_term", "needs_times", "review", "cancelled"}
    )
    job.clear()
    job.status.state = "cancelled"
    return job.status
