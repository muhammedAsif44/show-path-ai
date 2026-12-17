"""Booking a meeting time, and the recap sent after a meeting. All tables have Row-Level Security.

- Availability: when a product's team takes meetings (one row per product).
  weekly = {"mon": [["10:00", "17:00"]], "tue": [...], ...} in the product's time zone.
- Booking: one booked time. The email is proved with a 6-digit code before it is confirmed.
- MeetingRecap: the questions and short answers of one meeting (blurred), and whether the recap
  email went out. No screen pictures are ever stored here.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from showpath_api.db.base import Base


def _fk(target: str, nullable: bool = False) -> Mapped[Any]:
    return mapped_column(
        UUID(as_uuid=True),
        ForeignKey(target, ondelete="CASCADE" if not nullable else "SET NULL"),
        nullable=nullable,
        index=True,
    )


def _now() -> Mapped[datetime]:
    return mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.clock_timestamp()
    )


class Availability(Base):
    __tablename__ = "availability"

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), primary_key=True
    )
    company_id: Mapped[uuid.UUID] = _fk("companies.id")
    timezone: Mapped[str] = mapped_column(Text, nullable=False, server_default="Asia/Kolkata")
    slot_minutes: Mapped[int] = mapped_column(Integer, nullable=False, server_default="30")
    weekly: Mapped[dict[str, list[list[str]]]] = mapped_column(
        JSONB, nullable=False, server_default="{}"
    )


class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = (
        # Two confirmed bookings can never share a start time.
        Index(
            "uq_bookings_confirmed_slot",
            "product_id",
            "starts_at",
            unique=True,
            postgresql_where=text("status = 'confirmed'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = _fk("companies.id")
    product_id: Mapped[uuid.UUID] = _fk("products.id")
    name: Mapped[str] = mapped_column(Text, nullable=False)
    email: Mapped[str] = mapped_column(Text, nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="pending")
    code_hash: Mapped[str] = mapped_column(Text, nullable=False)
    code_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    code_tries: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    invite_id: Mapped[uuid.UUID | None] = _fk("invites.id", nullable=True)
    reminded_24h: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    reminded_15m: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    created_at: Mapped[datetime] = _now()


class MeetingRecap(Base):
    __tablename__ = "meeting_recaps"

    meeting_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("meetings.id", ondelete="CASCADE"), primary_key=True
    )
    company_id: Mapped[uuid.UUID] = _fk("companies.id")
    # [{"question": "...", "answer": "..."}], blurred by the agent and again by the API.
    questions: Mapped[list[dict[str, str]]] = mapped_column(
        JSONB, nullable=False, server_default="[]"
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    created_at: Mapped[datetime] = _now()
