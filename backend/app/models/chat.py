"""Chat memory candidates keep the user's words and the exact rule they can approve."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Candidate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: Literal["unavailable", "preference", "fact"]
    title: str = Field(min_length=1, max_length=160)
    evidence: str = Field(min_length=1, max_length=500)
    weekdays: list[int] = Field(default_factory=list, max_length=7)
    start_minute: int | None = Field(default=None, ge=0, lt=1440)
    end_minute: int | None = Field(default=None, ge=0, le=1440)

    @model_validator(mode="after")
    def validate_window(self):
        if self.kind == "unavailable":
            if not self.weekdays or any(not 1 <= d <= 7 for d in self.weekdays):
                raise ValueError("Use ISO weekdays, Monday=1 through Sunday=7")
            if (
                self.start_minute is None
                or self.end_minute is None
                or self.start_minute == self.end_minute
            ):
                raise ValueError("A reserved interval needs two distinct minute offsets")
            self.weekdays = sorted(set(self.weekdays))
        elif self.weekdays or self.start_minute is not None or self.end_minute is not None:
            raise ValueError("Only unavailable periods reserve time")
        return self


class Memory(Candidate):
    id: UUID
    session_id: UUID
    request_id: UUID
    status: Literal["pending", "saved", "ignored", "undone"]


class Extraction(BaseModel):
    items: list[Candidate] = Field(max_length=5)


class MemoryDecision(BaseModel):
    decision: Literal["remember", "ignore", "undo"]
