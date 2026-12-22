"""Request and response shapes for human join-in, transcripts and knowledge suggestions."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

HandoffReason = Literal[
    "asked_for_person", "not_answered", "frustrated", "sensitive_topic", "ai_tool"
]
Speaker = Literal["customer", "presenter", "staff"]


# --- from the agent (/internal) ---


class MeetingLiveBody(BaseModel):
    product_id: uuid.UUID


class RecentLine(BaseModel):
    speaker: Speaker
    text: str = Field(max_length=2000)


class HandoffCreate(BaseModel):
    product_id: uuid.UUID
    reason: HandoffReason
    last_question: str = Field(default="", max_length=1000)
    page_key: str | None = Field(default=None, max_length=200)
    recent: list[RecentLine] = Field(default_factory=list, max_length=20)


class HandoffCreated(BaseModel):
    handoff_id: uuid.UUID
    already_open: bool = False


class HandoffStateBody(BaseModel):
    product_id: uuid.UUID
    state: Literal["joined", "ended"]
    staff_identity: str | None = Field(default=None, max_length=200)


class TranscriptLineIn(BaseModel):
    speaker: Speaker
    name: str = Field(default="", max_length=80)
    text: str = Field(min_length=1, max_length=2000)
    at_ms: int  # when it was said, epoch milliseconds


class TranscriptBatch(BaseModel):
    product_id: uuid.UUID
    lines: list[TranscriptLineIn] = Field(max_length=200)


# --- for the admin panel ---


class HandoffRow(BaseModel):
    id: uuid.UUID
    reason: str
    reason_text: str
    summary: str
    last_question: str
    page_key: str | None
    status: str
    staff_name: str | None
    alert_error: str
    created_at: datetime


class LiveMeeting(BaseModel):
    id: uuid.UUID
    customer_name: str
    role: str | None
    language: str
    created_at: datetime
    handoff: HandoffRow | None


class StaffJoin(BaseModel):
    """Open `join_url` in a new tab: the token travels after '#', so no server ever logs it."""

    join_url: str


class TranscriptLineOut(BaseModel):
    id: uuid.UUID
    speaker: Speaker
    speaker_name: str
    text: str
    spoken_at: datetime


class TranscriptView(BaseModel):
    meeting_id: uuid.UUID
    customer_name: str
    retention_days: int
    lines: list[TranscriptLineOut]


class SuggestionCreate(BaseModel):
    meeting_id: uuid.UUID | None = None
    question: str = Field(min_length=3, max_length=1000)
    answer: str = Field(min_length=3, max_length=4000)


class SuggestionEdit(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    answer: str = Field(min_length=3, max_length=4000)


class SuggestionRow(BaseModel):
    id: uuid.UUID
    meeting_id: uuid.UUID | None
    question: str
    answer: str
    status: str
    created_at: datetime


class CompanySettings(BaseModel):
    transcript_retention_days: int = Field(ge=0, le=3650)
    # How many hours a human onboarding takes (Insights estimates the hours the AI saved).
    human_onboarding_hours: float = Field(default=2, ge=0, le=1000)


class CompanySettingsUpdate(BaseModel):
    """Send only what changes."""

    transcript_retention_days: int | None = Field(default=None, ge=0, le=3650)
    human_onboarding_hours: float | None = Field(default=None, ge=0, le=1000)
