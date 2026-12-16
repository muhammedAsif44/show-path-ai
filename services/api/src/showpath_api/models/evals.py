"""The company's own test questions for the AI, and the results of running them (with RLS)."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from showpath_api.db.base import Base


def _id() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _fk(target: str) -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True), ForeignKey(target, ondelete="CASCADE"), nullable=False, index=True
    )


def _created() -> Mapped[datetime]:
    # clock_timestamp: rows made in one transaction still keep their order.
    return mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.clock_timestamp()
    )


class EvalQuestion(Base):
    """One question with exactly one expectation: a task, some words, or "not sure"."""

    __tablename__ = "eval_questions"

    id: Mapped[uuid.UUID] = _id()
    company_id: Mapped[uuid.UUID] = _fk("companies.id")
    product_id: Mapped[uuid.UUID] = _fk("products.id")
    question: Mapped[str] = mapped_column(Text, nullable=False)
    workflow: Mapped[str | None] = mapped_column(Text, nullable=True)  # task key
    facts: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default="{}")
    not_sure: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    created_at: Mapped[datetime] = _created()


class EvalRun(Base):
    __tablename__ = "eval_runs"

    id: Mapped[uuid.UUID] = _id()
    company_id: Mapped[uuid.UUID] = _fk("companies.id")
    product_id: Mapped[uuid.UUID] = _fk("products.id")
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="queued")
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    scores: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, server_default="[]")
    failures: Mapped[list[str]] = mapped_column(JSONB, nullable=False, server_default="[]")
    error: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    created_at: Mapped[datetime] = _created()
