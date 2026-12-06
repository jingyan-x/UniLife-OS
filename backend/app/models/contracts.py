"""Public v1 payloads for the local REST and event-stream interfaces."""
from datetime import date
from typing import Annotated, Literal, Union
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, JsonValue, model_validator

from ..core.config import API_VERSION
from .chat import Memory


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


Text = Annotated[str, Field(min_length=1)]
Load = Literal["low", "medium", "high"]
Decision = Literal["confirm", "cancel"]
AssetKind = Literal["certificate", "transcript", "experience", "proof", "other"]


class HealthResponse(Contract):
    status: Literal["ok"] = "ok"
    service: Literal["unilife"] = "unilife"
    api_version: Literal["1"] = API_VERSION


class StudentProfile(Contract):
    id: UUID
    grade: Text
    college: Text
    major: Text
    goals: list[Text]
    daily_energy_budget: int = Field(ge=0)
    political_affiliation: Text | None = None
    name: Text | None = None
    student_id: Text | None = None


class AssetItem(Contract):
    origin: Literal["suat"] | None = None
    id: UUID
    file_id: UUID
    title: Text
    kind: AssetKind
    fields: dict[str, str]
    created_at: AwareDatetime


class MicroStarter(Contract):
    action: Text
    minutes: int = Field(ge=1, le=15)


class EnergyTask(Contract):
    id: UUID
    title: Text
    deadline: AwareDatetime
    estimated_minutes: int = Field(gt=0)
    cognitive_load: Load
    micro_starter: MicroStarter | None = None
    depends_on: list[UUID] = Field(default_factory=list)
    completed: bool = False

    @model_validator(mode="after")
    def validate_steps(self):
        if self.id in self.depends_on or len(set(self.depends_on)) != len(self.depends_on):
            raise ValueError("dependencies must be distinct and exclude the task itself")
        if self.estimated_minutes > 60 and self.micro_starter is None:
            raise ValueError("tasks longer than 60 minutes require a micro starter")
        if self.micro_starter and self.micro_starter.minutes > self.estimated_minutes:
            raise ValueError("starter exceeds task duration")
        return self


class Prerequisite(Contract):
    action: Text
    evidence: Text
    suggested_lead_days: int = Field(ge=1)


class NoticeIntel(Contract):
    id: UUID
    title: Text
    is_relevant: bool
    relevance_reason: Text
    deadline: AwareDatetime | None = None
    deadline_evidence: Text | None = None
    prerequisites: list[Prerequisite] = Field(default_factory=list, max_length=3)

    @model_validator(mode="after")
    def check_archived_notice(self):
        if not self.is_relevant and self.prerequisites:
            raise ValueError("irrelevant notices cannot propose tasks")
        return self


class WeekMetrics(Contract):
    weekly_free_study_hours: float = Field(ge=0, le=168)
    high_load_days: int = Field(ge=0, le=7)
    weekly_rest_hours: float = Field(ge=0, le=168)


class WeekDelta(Contract):
    weekly_free_study_hours: float = Field(ge=-168, le=168)
    high_load_days: int = Field(ge=-7, le=7)
    weekly_rest_hours: float = Field(ge=-168, le=168)


class WhatIfSimulationResult(Contract):
    week_start: date
    baseline: WeekMetrics
    scenario: WeekMetrics
    delta: WeekDelta
    assumptions: list[Text]
    advice: Text | None = None


class HypotheticalItem(Contract):
    title: Text
    weekly_contact_minutes: int = Field(ge=0, le=10080)
    weekly_study_minutes: int = Field(ge=0, le=10080)
    cognitive_load: Load
    duration_weeks: int = Field(ge=1)
    credits: float | None = Field(default=None, ge=0)


class SimulationRequest(Contract):
    week_start: date
    additions: list[HypotheticalItem] = Field(min_length=1)

    @model_validator(mode="after")
    def check_week_start(self):
        if self.week_start.weekday() != 0:
            raise ValueError("week_start must be a Monday")
        return self


class UploadReceipt(Contract):
    file_id: UUID
    filename: Text
    media_type: Text
    size_bytes: int = Field(ge=0)


class AssetPage(Contract):
    items: list[AssetItem]
    next_cursor: str | None


class ScheduleBlock(Contract):
    id: UUID
    task_id: UUID | None = None
    title: Text
    kind: Literal["class", "exam", "task", "buffer", "preference"]
    cognitive_load: Load = "medium"
    course_id: UUID | None = None
    course_type: Text | None = None
    credits: float | None = Field(default=None, ge=0, le=40)
    school: str | None = None
    term_start: date | None = None
    location: str | None = None
    teacher: str | None = None
    start: AwareDatetime
    end: AwareDatetime

    @model_validator(mode="after")
    def check_interval(self):
        if self.end <= self.start:
            raise ValueError("end must be after start")
        return self


class CalendarBlock(ScheduleBlock):
    model_config = ConfigDict(from_attributes=True)
    load_reason: Text | None = None


class ScheduleView(Contract):
    tasks: list[EnergyTask]
    blocks: list[ScheduleBlock]
    course_load_reasons: dict[UUID, str] = Field(default_factory=dict)
    conflicts: list[str] = Field(default_factory=list)


class AgentRequest(Contract):
    request_id: UUID
    text: Text | None = None
    file_ids: list[UUID] = Field(default_factory=list, max_length=8)
    simulation: SimulationRequest | None = None
    action: Literal["reschedule_overdue_tasks", "assess_course_load"] | None = None
    session_id: UUID | None = None
    workspace_view: Literal["agenda", "assets", "simulation", "life", "campus", "settings"] | None = None
    view_week: date | None = None

    @model_validator(mode="after")
    def check_input(self):
        sources = [bool(self.text or self.file_ids), self.simulation is not None, self.action is not None]
        if sum(sources) != 1:
            raise ValueError("provide one inbox submission, a simulation, or a workbench action")
        if self.session_id and (not self.text or self.action or self.simulation or len(self.text) > 16000):
            raise ValueError("chat requires a message of 1–16000 characters")
        if self.action == "assess_course_load" and (not self.view_week or self.view_week.weekday() != 0):
            raise ValueError("course load assessment requires the selected Monday")
        if (self.workspace_view or (self.view_week and self.action != "assess_course_load")) and not self.session_id:
            raise ValueError("view context requires a chat session")
        return self


class ApprovalDecision(Contract):
    run_id: UUID
    revision: int = Field(ge=1)
    decision: Decision


class ApprovalReceipt(ApprovalDecision):
    task_id: UUID


class RunPayload(Contract):
    run_id: UUID


class PlanPayload(RunPayload):
    steps: list[Text] = Field(min_length=1)


class ToolStartPayload(RunPayload):
    call_id: Text
    tool: Text


class ToolResultPayload(RunPayload):
    call_id: Text
    tool: Text | None = None
    ok: bool
    summary: Text


class FieldChange(Contract):
    field: Text
    before: JsonValue
    after: JsonValue


class ApprovalPayload(RunPayload):
    permission: Literal["WRITE_CRITICAL"] = "WRITE_CRITICAL"
    task_id: UUID
    revision: int = Field(ge=1)
    summary: Text
    diff: list[FieldChange]


class TokenPayload(RunPayload):
    # Spaces and newlines between streamed pieces belong to the displayed answer.
    model_config = ConfigDict(str_strip_whitespace=False)
    text: str


class ExportResult(Contract):
    kind: Literal["export"] = "export"
    export_id: UUID


class MissingResult(Contract):
    kind: Literal["missing"] = "missing"
    items: list[Text]


class SimulationOutcome(Contract):
    kind: Literal["simulation"] = "simulation"
    request: SimulationRequest
    report: WhatIfSimulationResult


class CourseLoadReceipt(Contract):
    kind: Literal["course_load_update"] = "course_load_update"
    changes: list[FieldChange]
    unresolved: list[str]


LocalControl = Literal["model_settings", "profile", "school_sync", "academic_records", "submission_check",
                       "ledger_csv", "opportunity_ics", "ledger_import"]


class ControlOutcome(Contract):
    kind: Literal["local_control"] = "local_control"
    control: LocalControl
    month: date | None = None


class WriteReceipt(Contract):
    kind: Literal["write_receipt"] = "write_receipt"
    summary: Text


class SubmissionFinding(Contract):
    status: str
    group: str
    rule: str
    detail: str
    evidence: str


class SubmissionReport(Contract):
    kind: Literal["submission_report"] = "submission_report"
    checks: list[SubmissionFinding]


SingleResult = Annotated[Union[ExportResult, MissingResult, SimulationOutcome, CourseLoadReceipt, ControlOutcome, WriteReceipt, SubmissionReport],
                         Field(discriminator="kind")]


class ChatActions(Contract):
    kind: Literal["actions"] = "actions"
    items: list[SingleResult]


WorkbenchResult = Annotated[Union[SingleResult, ChatActions], Field(discriminator="kind")]


class DonePayload(RunPayload):
    status: Literal["completed", "cancelled"]
    result: WorkbenchResult | None = None


class ErrorPayload(RunPayload):
    code: Text
    message: Text


class PlanEvent(Contract):
    type: Literal["plan"]
    payload: PlanPayload


class ToolStartEvent(Contract):
    type: Literal["tool_start"]
    payload: ToolStartPayload


class ToolResultEvent(Contract):
    type: Literal["tool_result"]
    payload: ToolResultPayload


class ApprovalEvent(Contract):
    type: Literal["hitl_required"]
    payload: ApprovalPayload


class TokenEvent(Contract):
    type: Literal["token"]
    payload: TokenPayload


class DoneEvent(Contract):
    type: Literal["done"]
    payload: DonePayload


class ErrorEvent(Contract):
    type: Literal["error"]
    payload: ErrorPayload


class SuggestionPayload(RunPayload):
    memory: Memory


class SuggestionEvent(Contract):
    type: Literal["memory_suggestion"]
    payload: SuggestionPayload


AgentEvent = Annotated[Union[PlanEvent, ToolStartEvent, ToolResultEvent, ApprovalEvent,
                             TokenEvent, DoneEvent, ErrorEvent, SuggestionEvent], Field(discriminator="type")]
