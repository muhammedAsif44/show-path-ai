"""Insights data: the customer's questions (blurred) and the groups the nightly job makes of them.

All tables have company_id + Row-Level Security (migration 0013).
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from showpath_api.db.base import Base

GROUP_KINDS = ("topic", "gap")


def _fk(target: str, nullable: bool = False) -> Mapped[Any]:
    return mapped_column(UUID(as_uuid=True), ForeignKey(target), nullable=nullable, index=True)


class QuestionGroup(Base):
    """Questions that mean the same thing. "topic" = all questions, "gap" = unanswered only."""

    __tablename__ = "question_groups"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = _fk("companies.id")
    product_id: Mapped[uuid.UUID] = _fk("products.id")
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)  # short, made by the AI
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class InsightQuestion(Base):
    """One question a customer asked in a meeting. The text is blurred (no numbers or emails)."""

    __tablename__ = "insight_questions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = _fk("companies.id")
    product_id: Mapped[uuid.UUID] = _fk("products.id")
    meeting_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False,
        index=True,
    )  # fmt: skip
    asked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    page_key: Mapped[str | None] = mapped_column(Text, nullable=True)  # our page card, if known
    answered: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    group_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("question_groups.id", ondelete="SET NULL"), nullable=True
    )
    gap_group_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("question_groups.id", ondelete="SET NULL"), nullable=True
    )


class InsightRun(Base):
    """A note that a job ran for a product ("daily" or "weekly"), so it never runs twice."""

    __tablename__ = "insight_runs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = _fk("companies.id")
    product_id: Mapped[uuid.UUID] = _fk("products.id")
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    ran_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
