"""How the AI presenter looks and talks for one product. Protected by Row-Level Security."""

import uuid

from sqlalchemy import CheckConstraint, ForeignKey, Text
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from showpath_api.db.base import Base


class PresenterSettings(Base):
    __tablename__ = "presenter_settings"
    __table_args__ = (CheckConstraint("tone IN ('friendly', 'formal')", name="ck_presenter_tone"),)

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), primary_key=True
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False, server_default="Maya")
    avatar: Mapped[str] = mapped_column(Text, nullable=False, server_default="none")  # P13
    avatar_id: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    voice: Mapped[str] = mapped_column(Text, nullable=False, server_default="")  # "" = default
    languages: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default="{en}")
    greeting: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    tone: Mapped[str] = mapped_column(Text, nullable=False, server_default="friendly")
    arrow_color: Mapped[str] = mapped_column(Text, nullable=False, server_default="#FF6B4A")
    booking_url: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
