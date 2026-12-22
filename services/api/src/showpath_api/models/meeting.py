import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, SmallInteger, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from showpath_api.db.base import Base


class Meeting(Base):
    __tablename__ = "meetings"
    __table_args__ = (
        CheckConstraint("language IN ('en', 'ml', 'hi')", name="ck_meetings_language"),
        CheckConstraint("status IN ('created', 'live', 'ended')", name="ck_meetings_status"),
        CheckConstraint("rating IS NULL OR (rating BETWEEN 1 AND 5)", name="ck_meetings_rating"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id"), nullable=False, index=True
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("products.id"), nullable=False, index=True
    )
    customer_name: Mapped[str] = mapped_column(Text, nullable=False)
    customer_email: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str | None] = mapped_column(Text, nullable=True)
    invite_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("invites.id", name="fk_meetings_invite_id_invites"),
        nullable=True,
        index=True,
    )
    # The person, found by email: their plan progress follows them to the next meeting.
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False, server_default="customer")
    build_status: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    build_error: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    # What the meeting used (minutes, characters, tokens), sent by the agent at the end.
    usage: Mapped[dict[str, float] | None] = mapped_column(JSONB, nullable=True)
    language: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="created")
    room_name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # The customer's rating just before leaving (1 to 5 stars) and an optional comment (blurred).
    rating: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    rating_comment: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
