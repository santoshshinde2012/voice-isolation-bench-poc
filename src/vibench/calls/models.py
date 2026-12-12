from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

CallStatus = Literal["in_progress", "summarizing", "complete", "failed", "no_transcript"]
Speaker = Literal["caller", "assistant"]


class CallModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class Utterance(CallModel):
    speaker: Speaker
    text: str
    timestamp: datetime


class ActionItem(CallModel):
    task: str
    owner: str | None
    due_date: date | None


class CallSummary(CallModel):
    overview: str
    notes: list[str]
    actions: list[ActionItem]


class CallEntry(CallModel):
    id: str
    started_at: datetime
    ended_at: datetime | None
    status: CallStatus


class CallListItem(CallEntry):
    summary: str | None


class CallDetail(CallEntry):
    transcript: list[Utterance]
    summary: CallSummary | None
    failure_message: str | None
