"""Native workbench endpoints for personal records, campus coordination and submission checks."""

import asyncio
import json
from dataclasses import asdict
from datetime import date, datetime, timedelta
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, File, Form, Request, Response, UploadFile
from pydantic import Field
from pydantic_ai import Agent

from .agents.harness import RequestError
from .models.contracts import Contract, Text
from .tools import student_life as life
from .tools.calendar import schedule_view
from .tools.energy_scheduler_engine import CAMPUS
from modules import campus_planning as planning
from modules import public_requirements, submission_check as preflight, submission_documents as documents

router = APIRouter(prefix="/api")


def checked(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except (ValueError, TypeError) as exc:
        raise RequestError(422, "invalid_input", str(exc)) from exc


@router.get("/life")
def life_view(request: Request, month: date | None = None):
    return checked(life.overview, request.app.state.harness.store, month)


@router.post("/life")
def save_life(value: life.SaveLife, request: Request):
    checked(life.apply_change, request.app.state.harness.store, value)
    return {"id": value.id}


@router.get("/life/calendar.ics")
def calendar(request: Request):
    rows = life.overview(request.app.state.harness.store)["reminders"]
    return Response(
        life.opportunities.export_calendar(rows),
        media_type="text/calendar",
        headers={"Content-Disposition": 'attachment; filename="unilife.ics"'},
    )


@router.get("/life/ledger.csv")
def ledger_csv(request: Request, month: date):
    rows = life.overview(request.app.state.harness.store, month)["finance"]["recent_transactions"]
    return Response(
        life.finance.ledger_csv(rows),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="ledger.csv"'},
    )


@router.post("/life/import-ledger")
async def import_ledger(request: Request, file: UploadFile = File()):
    raw = await read_file(file, life.finance.MAX_CSV_BYTES)
    with life.business_data(request.app.state.harness.store):
        added, skipped = checked(life.finance.import_ledger_csv, raw)
    return {"added": added, "skipped": skipped}


class CashFlow(Contract):
    date: date
    amount: float = Field(gt=0)


class CashPlan(Contract):
    balance: float = Field(ge=0)
    bills: list[CashFlow] = Field(default_factory=list, max_length=20)
    income: list[CashFlow] = Field(default_factory=list, max_length=20)


@router.post("/life/cash-plan")
def cash_plan(value: CashPlan, request: Request):
    return cash_result(value, request.app.state.harness.store)


def cash_result(value, store):
    today = datetime.now(CAMPUS).date()
    summary = life.overview(store, today)["finance"]
    return checked(
        life.finance.month_cash_plan,
        today,
        value.balance,
        [r.model_dump(mode="json") for r in value.bills],
        [r.model_dump(mode="json") for r in value.income],
        summary,
    )


class Fit(Contract):
    title: Text
    due: datetime
    minutes: int = Field(ge=5, le=240)


@router.post("/campus/fit")
def fit(value: Fit, request: Request):
    return fit_result(value, request.app.state.harness.store)


def fit_result(value, store):
    from .models.contracts import EnergyTask, MicroStarter
    from .tools.energy_scheduler_engine import schedule_tasks

    now = datetime.now(CAMPUS)
    due = value.due.replace(tzinfo=CAMPUS) if value.due.tzinfo is None else value.due.astimezone(CAMPUS)
    if due <= now:
        raise RequestError(422, "past_deadline", "截止时间已经过去。")
    end = min(now.date() + timedelta(days=7), due.date() + timedelta(days=1))
    book = schedule_view(store, now.date(), end)
    budget = store.get("profile", "me")["daily_energy_budget"]
    task = EnergyTask(
        id=uuid4(),
        title=value.title,
        deadline=due,
        estimated_minutes=value.minutes,
        cognitive_load="medium",
        micro_starter=MicroStarter(action="整理所需材料", minutes=min(10, value.minutes)),
    )
    placed, _, blocked, _ = schedule_tasks([task], book.blocks, book.tasks, budget, now)
    return {"blocks": placed, "reason": blocked.get(str(task.id)), "deadline": due}


class Watch(Contract):
    uid: Text


@router.post("/life/recheck")
def recheck(value: Watch, request: Request):
    return recheck_result(value, request.app.state.harness.store)


def recheck_result(value, store, expected=None):
    saved = next((row for row in life.overview(store)["reminders"] if row["uid"] == value.uid), None)
    if not saved or not saved["source"]:
        raise RequestError(422, "missing_source", "请先保存带官方来源的事项。")
    evidence = checked(public_requirements.read_public_notice, saved["source"])
    from hashlib import sha256

    fingerprint = sha256(evidence["text"].encode()).hexdigest()
    previous = saved.get("checked_hash")
    note = (
        "首次取得公告原文。"
        if previous is None
        else "公告原文有变化，请核对日期。"
        if previous != fingerprint
        else "公告原文与上次一致。"
    )
    with life.business_data(store, expected=expected):
        if not life.opportunities.update_reminder(
            saved, checked_hash=fingerprint, checked_at=datetime.now(CAMPUS).isoformat(), check_note=note
        ):
            raise RequestError(409, "changed", "这条提醒已更新。")
    return {"note": note, "text": evidence["text"][:1800]}


class Invite(Contract):
    title: Text
    minutes: int
    starts: list[str] = Field(min_length=2, max_length=8)


class ResponseCodes(Contract):
    invitation: Text
    replies: list[str] = Field(default_factory=list, max_length=100)
    votes: list[str] | None = None
    participant: str = Field(default="", max_length=128)


def poll_info(store, poll):
    rows = []
    for a in poll.starts:
        z = a + timedelta(minutes=poll.minutes)
        schedule = schedule_view(store, a.date(), z.date() + timedelta(days=1))
        rows.append(
            {
                "start": a.strftime(planning.SLOT_FORMAT),
                "busy": any(b.start < z and a < b.end for b in schedule.blocks),
            }
        )
    return {"title": poll.title, "minutes": poll.minutes, "invitation": poll.invitation(), "slots": rows}


@router.post("/campus/invite")
def invite(value: Invite, request: Request):
    return poll_info(
        request.app.state.harness.store,
        checked(planning.make_poll, value.title, value.minutes, value.starts),
    )


@router.post("/campus/replies")
def replies(value: ResponseCodes, request: Request):
    return reply_result(value, request.app.state.harness.store)


def reply_result(value, store):
    poll = checked(planning.read_invitation, value.invitation)
    result = poll_info(store, poll)
    if value.votes is not None:
        if not value.participant:
            raise RequestError(422, "missing_participant", "缺少本人的回填编号。")
        result["reply"] = checked(poll.reply, tuple(value.votes), value.participant)
    count, votes, invalid = checked(planning.tally_replies, poll, value.replies)
    return {**result, "participants": count, "votes": votes, "invalid": invalid}


class Arrival(Contract):
    campus: Text
    span: Text
    speed: int = Field(ge=30, le=140)
    trips: Literal[1, 2] = 1
    activity: int = Field(ge=0, le=600)
    buffer: int = Field(ge=0, le=300)
    start: datetime
    deadline: datetime | None = None


@router.get("/campus/options")
def campus_options():
    return {
        "campuses": planning.CAMPUSES,
        "spans": list(planning.WALK_SPANS),
        "templates": preflight.TEMPLATES,
        "kinds": preflight.KINDS,
        "groups": preflight.GROUPS,
    }


@router.post("/campus/arrival")
def arrival(value: Arrival, request: Request):
    return arrival_result(value, request.app.state.harness.store)


def arrival_result(value, store):
    if value.campus not in planning.CAMPUSES:
        raise RequestError(422, "unknown_campus", "请选择校区。")
    start = (
        value.start.replace(tzinfo=CAMPUS)
        if value.start.tzinfo is None
        else value.start.astimezone(CAMPUS)
    )
    deadline = value.deadline
    if deadline is None:
        rows = schedule_view(store, start.date(), start.date() + timedelta(days=8)).blocks
        deadline = next(
            (b.start for b in rows if b.start >= start and b.kind in ("class", "exam")), None
        )
    if deadline is None:
        raise RequestError(422, "no_class", "近期没有下一门课，请填写最晚到达时间。")
    deadline = (
        deadline.replace(tzinfo=CAMPUS) if deadline.tzinfo is None else deadline.astimezone(CAMPUS)
    )
    area = planning.CAMPUSES[value.campus][0]
    walk = checked(planning.estimated_walk, area, value.span, value.speed, value.trips)
    return {
        **asdict(planning.plan_arrival(start, deadline, walk, value.activity, value.buffer)),
        "walk": walk,
        "deadline": deadline,
        "area": area,
    }


class Body(Contract):
    age: int = Field(ge=18, le=100)
    height: float = Field(ge=130, le=230)
    weight: float = Field(ge=35, le=300)
    sex: Literal["男", "女"]
    activity: Literal["久坐", "轻活动", "中等活动", "高活动"]
    waist: float | None = Field(default=None, gt=0, le=300)


@router.post("/life/estimates")
def estimates(value: Body):
    return checked(life.fitness_plan.adult_estimates, {"eligible": True, **value.model_dump()})


async def read_file(file, limit):
    try:
        data = await file.read(limit + 1)
    finally:
        await file.close()
    if len(data) > limit:
        raise RequestError(413, "too_large", "文件超出本地检查的大小限制。")
    return data


@router.post("/campus/requirements")
async def requirements(file: UploadFile = File()):
    content = await read_file(file, documents.MAX_REQUIREMENT_MB * 1024**2)
    return await asyncio.to_thread(checked, documents.extract_requirements, file.filename or "", content)


class Rule(Contract):
    group: Text
    kind: Text
    value: Text
    evidence: str = ""


class DraftRules(Contract):
    rules: list[Rule] = Field(max_length=preflight.MAX_RULES)


class Requirements(Contract):
    text: str = Field(min_length=1, max_length=documents.MAX_REQUIREMENT_CHARS)


@router.post("/campus/rules")
async def draft(value: Requirements, request: Request):
    return await draft_rules(value.text, request.app.state.harness.models.fast)


async def draft_rules(text, model):
    agent = Agent(
        model,
        output_type=DraftRules,
        instructions=f"按材料要求原文提出可编辑规则。group 为 {preflight.GROUPS}，kind 为 {preflight.KINDS}。evidence 必须逐字引用。",
    )
    try:
        rules = (await asyncio.wait_for(agent.run(text), 90)).output.rules
    except Exception as exc:
        raise RequestError(502, "model_unavailable", "规则模型未连接，可手工填写规则。") from exc
    return checked(
        preflight.parse_rules, [r.model_dump() for r in rules if r.evidence and r.evidence in text]
    )


@router.post("/campus/preflight")
async def check_files(
    rules: str = Form(),
    main: list[UploadFile] = File(default=[]),
    support: list[UploadFile] = File(default=[]),
    scan: bool = Form(True),
    name: str = Form(""),
    student_id: str = Form(""),
    body_start: int | None = Form(None),
    body_end: int | None = Form(None),
):
    if len(rules) > 20000:
        raise RequestError(422, "invalid_rules", "规则太长。")
    parsed = checked(preflight.parse_rules, checked(json.loads, rules))
    groups = {}
    total = 0
    for key, files in ((preflight.MAIN, main), (preflight.SUPPORT, support)):
        if len(files) > preflight.MAX_FILES_PER_GROUP:
            raise RequestError(413, "too_many", "单组材料太多。")
        groups[key] = []
        for file in files:
            raw = await read_file(file, min(preflight.MAX_FILE_MB * 1024**2, 80 * 1024**2 - total))
            total += len(raw)
            groups[key].append(preflight.SubmissionFile(file.filename or "", raw))
    if (body_start is not None or body_end is not None) and (
        not body_start or not body_end or not 1 <= body_start <= body_end
    ):
        raise RequestError(422, "invalid_pages", "请填写有效正文起止页。")
    return await asyncio.to_thread(
        checked,
        preflight.check_submission,
        parsed,
        groups,
        scan_identities=scan,
        body_range=(body_start, body_end) if body_start else None,
        identities=documents.IdentityTerms((name,) if name else (), (student_id,) if student_id else ()),
    )
