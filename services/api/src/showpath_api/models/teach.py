"""Teach mode: what was recorded in a teach session, and the drafts made from it.

Both tables are protected by Row-Level Security (migration 0006).
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Sequence, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from showpath_api.db.base import Base


def _id() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _fk(target: str) -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True), ForeignKey(target, ondelete="CASCADE"), nullable=False, index=True
    )


class TeachEvent(Base):
    """One thing that happened: a page seen, a click, or a sentence the expert said."""

    __tablename__ = "teach_events"

    id: Mapped[uuid.UUID] = _id()
    company_id: Mapped[uuid.UUID] = _fk("companies.id")
    meeting_id: Mapped[uuid.UUID] = _fk("meetings.id")
    seq: Mapped[int] = mapped_column(Integer, Sequence("teach_events_seq"), nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)  # snapshot | click | speech
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    screenshot_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Draft(Base):
    """A page card or task proposed by the computer. A person must accept it before it counts."""

    __tablename__ = "drafts"
    __table_args__ = (
        CheckConstraint("kind IN ('page', 'workflow')", name="ck_drafts_kind"),
        CheckConstraint("status IN ('draft', 'accepted', 'published')", name="ck_drafts_status"),
    )

    id: Mapped[uuid.UUID] = _id()
    company_id: Mapped[uuid.UUID] = _fk("companies.id")
    product_id: Mapped[uuid.UUID] = _fk("products.id")
    meeting_id: Mapped[uuid.UUID] = _fk("meetings.id")
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="draft")
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    screenshot_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
