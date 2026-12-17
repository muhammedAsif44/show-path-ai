"""Human join-in (handoff), meeting transcripts, and knowledge suggestions.

All three tables have company_id and Row-Level Security (migration 0012).

- Handoff: the AI asked for a person from the team. One row per request.
  status: requested -> joined -> ended (or ended straight away when nobody came).
- TranscriptLine: one spoken or typed line of a meeting (customer, presenter or staff).
  Text only, never audio or screen pictures. Deleted after the company's retention days.
- KnowledgeSuggestion: a staff answer someone wants the AI to learn. A manager reviews it;
  when approved it becomes a searchable chunk of kind "answer".
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from showpath_api.db.base import Base

HANDOFF_REASONS = (
    "asked_for_person",
    "not_answered",
    "frustrated",
    "sensitive_topic",
    "ai_tool",
    "staff_joined",  # a team member joined from Live meetings without being asked
)
HANDOFF_STATUSES = ("requested", "joined", "ended")
SPEAKERS = ("customer", "presenter", "staff")
SUGGESTION_STATUSES = ("pending", "approved", "rejected")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _fk(target: str, nullable: bool = False) -> Mapped[Any]:
    return mapped_column(
        UUID(as_uuid=True),
        ForeignKey(target, ondelete="SET NULL" if nullable else "CASCADE"),
        nullable=nullable,
        index=True,
    )


def _now() -> Mapped[datetime]:
    return mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.clock_timestamp()
    )


class Handoff(Base):
    __tablename__ = "handoffs"
    __table_args__ = (
        CheckConstraint(_in("reason", HANDOFF_REASONS), name="ck_handoffs_reason"),
        CheckConstraint(_in("status", HANDOFF_STATUSES), name="ck_handoffs_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = _fk("companies.id")
    meeting_id: Mapped[uuid.UUID] = _fk("meetings.id")
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    # Short AI summary for the team (written by the alert job; blurred).
    summary: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    last_question: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    page_key: Mapped[str | None] = mapped_column(Text, nullable=True)  # our page card, if known
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="requested")
    staff_user_id: Mapped[uuid.UUID | None] = _fk("users.id", nullable=True)
    alert_error: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    created_at: Mapped[datetime] = _now()
    joined_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TranscriptLine(Base):
    __tablename__ = "transcript_lines"
    __table_args__ = (CheckConstraint(_in("speaker", SPEAKERS), name="ck_transcript_speaker"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = _fk("companies.id")
    meeting_id: Mapped[uuid.UUID] = _fk("meetings.id")
    speaker: Mapped[str] = mapped_column(Text, nullable=False)
    speaker_name: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    text: Mapped[str] = mapped_column(Text, nullable=False)
    spoken_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = _now()


class KnowledgeSuggestion(Base):
    __tablename__ = "knowledge_suggestions"
    __table_args__ = (
        CheckConstraint(_in("status", SUGGESTION_STATUSES), name="ck_suggestions_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = _fk("companies.id")
    product_id: Mapped[uuid.UUID] = _fk("products.id")
    meeting_id: Mapped[uuid.UUID | None] = _fk("meetings.id", nullable=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="pending")
    created_by: Mapped[uuid.UUID | None] = _fk("users.id", nullable=True)
    reviewed_by: Mapped[uuid.UUID | None] = _fk("users.id", nullable=True)
    chunk_id: Mapped[uuid.UUID | None] = _fk("chunks.id", nullable=True)
    created_at: Mapped[datetime] = _now()
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
