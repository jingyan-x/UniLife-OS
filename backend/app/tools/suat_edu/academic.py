"""Local projection of the selected exam and grade fields. No model or login credentials."""

import csv
import hashlib
import io
import json
from datetime import date, datetime, time
from typing import Literal
from uuid import NAMESPACE_URL, uuid5

from pydantic import Field, model_validator
from ...models.contracts import AssetItem, Contract, ScheduleBlock, Text
from ..energy_scheduler_engine import CAMPUS


class Selection(Contract):
    resources: list[Literal["timetable", "exams", "grades"]] = Field(
        default_factory=lambda: ["timetable"], min_length=1, max_length=3
    )

    @model_validator(mode="after")
    def order(self):
        self.resources = [s for s in ("timetable", "exams", "grades") if s in self.resources]
        return self


class Exam(Contract):
    course: Text = Field(max_length=200)
    exam_type: str = Field(default="", max_length=40)
    day: date
    start: time
    end: time
    location: str = Field(default="", max_length=200)
    seat: str = Field(default="", max_length=24)
    status: str = Field(default="", max_length=40)
    term: str = Field(default="", max_length=30)

    @model_validator(mode="after")
    def ordered(self):
        if self.start.tzinfo or self.end.tzinfo or self.end <= self.start:
            raise ValueError("考试起止时间无效")
        return self


class Grade(Contract):
    term: Text = Field(max_length=32)
    course: Text = Field(max_length=200)
    code: str = Field(default="", max_length=80)
    credits: str = Field(default="", max_length=32)
    point: str = Field(default="", max_length=32)
    grade: str = Field(default="", max_length=64)
    attempt: str = Field(default="", max_length=48)


def projection(store, exams, grades):
    """Upsert observed rows only; an empty/filtered page never erases the previous snapshot."""
    revision, data = store.snapshot("block", "school_exam", "school_grade", "asset", "upload")
    existing = {
        kind: {row.get("id", row.get("file_id")): row for row in rows} for kind, rows in data.items()
    }
    changes = []
    assets = []
    counts = {"exams": 0, "grades": 0}
    updated = {"exams": 0, "grades": 0}
    instances = {}
    exams = {e.model_dump_json(): e for e in exams}.values()
    for exam in sorted(exams, key=lambda e: (e.day, e.start, e.course, e.location)):
        scope = exam.term or str(exam.day.year)
        group = (scope, exam.course, exam.exam_type)
        ordinal = instances.get(group, 0)
        instances[group] = ordinal + 1
        key = uuid5(NAMESPACE_URL, json.dumps(["suat:exam", *group, ordinal], ensure_ascii=False))
        a = datetime.combine(exam.day, exam.start, CAMPUS)
        z = datetime.combine(exam.day, exam.end, CAMPUS)
        block = ScheduleBlock(
            id=key,
            kind="exam",
            title=exam.course + " " + (exam.exam_type or "考试"),
            school="suat",
            location=exam.location or None,
            start=a,
            end=z,
            cognitive_load="high",
        )
        detail = {"id": str(key), **exam.model_dump(mode="json")}
        old = existing["block"].get(str(key))
        if old and (old.get("kind") != "exam" or old.get("school") != "suat"):
            raise ValueError("考试编号与其他来源的日程冲突。")
        if existing["school_exam"].get(str(key)) != detail:
            changes.extend([("school_exam", key, detail), ("block", key, block.model_dump(mode="json"))])
            updated["exams"] += 1
        counts["exams"] += 1
    terms = set()
    grade_slots = {}
    grades = {g.model_dump_json(): g for g in grades}.values()
    for grade in sorted(grades, key=lambda g: (g.term, g.code, g.course, g.attempt, g.grade, g.point)):
        group = (grade.term, grade.code or grade.course, grade.attempt)
        ordinal = grade_slots.get(group, 0)
        grade_slots[group] = ordinal + 1
        key = str(uuid5(NAMESPACE_URL, json.dumps(["suat:grade", *group, ordinal], ensure_ascii=False)))
        row = {"id": key, **grade.model_dump(mode="json")}
        if existing["school_grade"].get(key) != row:
            changes.append(("school_grade", key, row))
            updated["grades"] += 1
        existing["school_grade"][key] = row
        terms.add(grade.term)
        counts["grades"] += 1
    for term in sorted(terms):
        rows = sorted(
            (r for r in existing["school_grade"].values() if r["term"] == term),
            key=lambda r: (r["course"], r["id"]),
        )
        fields = {"学期": term, "课程门数": str(len(rows))}
        out = io.StringIO(newline="")
        writer = csv.writer(out)
        writer.writerow(["学期", "课程名称", "课程代码", "学分", "绩点", "成绩"])
        labels = {}
        for row in rows:
            cells = [row[k] for k in ("term", "course", "code", "credits", "point", "grade")]
            writer.writerow(
                ["'" + c if c.startswith(("=", "+", "-", "@", "\t", "\r")) else c for c in cells]
            )
            title = row["course"] + (f"（{row['code']}）" if row["code"] else "")
            if row.get("attempt"):
                title += "·" + row["attempt"]
            labels[title] = labels.get(title, 0) + 1
            if labels[title] > 1:
                title += f"·记录{labels[title]}"
            for label, k in (("成绩", "grade"), ("学分", "credits"), ("绩点", "point")):
                if row[k]:
                    fields[f"{title}·{label}"] = row[k]
        payload = out.getvalue().encode("utf-8-sig")
        file_id = uuid5(NAMESPACE_URL, "suat:transcript:" + hashlib.sha256(payload).hexdigest())
        key = uuid5(NAMESPACE_URL, "suat:transcript:" + term)
        old = existing["asset"].get(str(key))
        if old and old["file_id"] == str(file_id):
            continue
        path = store.directory("uploads") / str(file_id)
        if not path.exists():
            # Content-addressed cache; publish a complete file before the SQLite transaction references it.
            import tempfile, os

            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
                tmp.write(payload)
            try:
                os.replace(tmp.name, path)
            finally:
                from pathlib import Path

                Path(tmp.name).unlink(missing_ok=True)
        changes.append(
            (
                "upload",
                file_id,
                {
                    "file_id": str(file_id),
                    "filename": f"教务成绩摘录-{term}.csv",
                    "media_type": "text/csv",
                    "size_bytes": len(payload),
                },
            )
        )
        assets.append(
            AssetItem(
                id=key,
                file_id=file_id,
                title=f"{term} 教务成绩摘录",
                kind="transcript",
                origin="suat",
                fields=fields,
                created_at=old["created_at"] if old else datetime.now(CAMPUS),
            )
        )
    if assets:
        store.save_assets(assets, revision, records=changes)
    elif changes:
        store.save(changes, expected=revision)
    return {"observed": counts, "updated": updated}
