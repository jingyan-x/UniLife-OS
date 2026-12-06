"""Normalize an authorized term export into dated, source-owned campus blocks."""

import json
import re
from datetime import date, datetime, time, timedelta
from threading import Event
from typing import Annotated, Protocol
from uuid import NAMESPACE_URL, uuid5

from pydantic import Field, model_validator

from ...models.contracts import Contract, ScheduleBlock
from ..energy_scheduler_engine import CAMPUS
from .browser import BrowserTable, receive_table
from .tables import WEEKDAYS, parse_csv

CLOCK_RANGE = r"^(?:[01]\d|2[0-3]):[0-5]\d-(?:[01]\d|2[0-3]):[0-5]\d$"


class Term(Contract):
    start: date
    weeks: int = Field(ge=1, le=53)
    periods: dict[Annotated[int, Field(ge=1, le=30)], Annotated[str, Field(pattern=CLOCK_RANGE)]] = (
        Field(default_factory=dict)
    )

    @model_validator(mode="after")
    def valid_term(self):
        if self.start.weekday() != 0 or not 1900 <= self.start.year <= 2199:
            raise ValueError("学期须从教学第一周的周一开始")
        last_end = ""
        for key in sorted(self.periods):
            start, end = self.periods[key].split("-")
            if start >= end or start < last_end:
                raise ValueError("节次时间须依次递增且不能重叠")
            last_end = end
        return self


class MissingPeriods(ValueError):
    def __init__(self, periods):
        self.periods = sorted(periods)
        super().__init__("请补充课表所用节次的起止时间。")


class SchoolAdapter(Protocol):
    school: str

    def capture(
        self, cancelled: Event, connected: Event, *, automatic: bool = False, resources=("timetable",)
    ) -> BrowserTable: ...
    def infer_term(self, capture: BrowserTable, saved: dict | None) -> Term | None: ...
    def blocks(self, payload: bytes, term: Term) -> dict[str, ScheduleBlock]: ...


def _periods(spec):
    numbers = [int(n) for n in re.findall(r"\d+", spec)]
    return range(numbers[0], numbers[-1] + 1) if "-" in spec else numbers


class SUATAdapter:
    school = "suat"

    def capture(self, cancelled, connected, *, automatic=False, resources=("timetable",)):
        return receive_table(cancelled, connected, timeout=300, automatic=automatic, resources=resources)

    def infer_term(self, capture, saved):
        try:
            start = date.fromisoformat(capture.first_monday or "")
        except ValueError:
            return None
        if start.weekday() != 0:
            return None
        prior = Term.model_validate(saved) if saved and saved["start"] == start.isoformat() else None
        rows = parse_csv(capture.csv, start)
        weeks = []
        for row in rows:
            if row.get("date"):
                weeks.append((date.fromisoformat(row["date"]) - start).days // 7 + 1)
            elif row.get("weeks"):
                weeks.extend(row["weeks"])
            elif prior is None:
                return None
        coverage = max(weeks + [prior.weeks if prior else 1])
        return Term(start=start, weeks=coverage, periods=prior.periods if prior else {})

    def blocks(self, payload, term):
        rows = parse_csv(payload, term.start)
        missing = {
            p
            for row in rows
            if row["time"].startswith("第")
            for p in _periods(row["time"])
            if p not in term.periods
        }
        if missing:
            raise MissingPeriods(missing)
        result = {}
        stop = term.start + timedelta(weeks=term.weeks)
        for row in rows:
            if "date" in row:
                days = [date.fromisoformat(row["date"])]
            else:
                weekday = WEEKDAYS.index(row["weekday"])
                days = [
                    term.start + timedelta(weeks=w - 1, days=weekday)
                    for w in row.get("weeks", range(1, term.weeks + 1))
                ]
            clocks = (
                [term.periods[p] for p in _periods(row["time"])]
                if row["time"].startswith("第")
                else [row["time"]]
            )
            identity = row.get("course_code") or [row["course"], row["teacher"]]
            course = uuid5(
                NAMESPACE_URL, json.dumps([self.school, str(term.start), identity], ensure_ascii=False)
            )
            for day in days:
                if not term.start <= day < stop:
                    raise ValueError("课表日期或教学周超出了所选学期，请核对第一周和周数。")
                for clock in clocks:
                    a, z = (
                        datetime.combine(day, time.fromisoformat(t), CAMPUS) for t in clock.split("-")
                    )
                    key = uuid5(course, f"{day}/{clock}")
                    block = ScheduleBlock(
                        id=key,
                        course_id=course,
                        course_type=row["type"] if row["type"] != "未分类" else None,
                        kind="class",
                        title=row["course"],
                        school=self.school,
                        term_start=term.start,
                        teacher=row["teacher"] or None,
                        location=row["location"] or None,
                        credits=row.get("credits"),
                        start=a,
                        end=z,
                    )
                    prior = result.setdefault(str(key), block)
                    if prior != block:
                        raise ValueError("同一课程时段出现相互矛盾的记录，请核对教务课表视图。")
                    if len(result) > 12000:
                        raise ValueError("单学期超过 12000 个课程时段，请核对课表范围。")
        return result
