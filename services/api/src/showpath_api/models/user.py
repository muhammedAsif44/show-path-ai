"""Staff accounts: who can sign in to the admin panel, and what they may do.

These tables are read before we know the company (sign-in), so they have no Row-Level Security.
Passwords, session ids and invite codes are stored only as hashes.
"""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from showpath_api.db.base import Base

ROLE_CHECK = "role IN ('owner', 'admin', 'editor', 'support')"


def _id() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _fk(target: str) -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True), ForeignKey(target, ondelete="CASCADE"), nullable=False, index=True
    )


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = _id()
    email: Mapped[str] = mapped_column(Text, nullable=False, unique=True)  # always lowercase
    name: Mapped[str] = mapped_column(Text, nullable=False)
    # Empty for people who only sign in with Google.
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Membership(Base):
    """One person in one company, with one role."""

    __tablename__ = "memberships"
    __table_args__ = (CheckConstraint(ROLE_CHECK, name="ck_memberships_role"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str] = mapped_column(Text, nullable=False)


class UserSession(Base):
    """One signed-in browser. Deleting the row signs that browser out at once."""

    __tablename__ = "user_sessions"

    token_hash: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[uuid.UUID] = _fk("users.id")
    company_id: Mapped[uuid.UUID] = _fk("companies.id")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TeamInvite(Base):
    """A one-time link to join a company's team."""

    __tablename__ = "team_invites"
    __table_args__ = (CheckConstraint(ROLE_CHECK, name="ck_team_invites_role"),)

    id: Mapped[uuid.UUID] = _id()
    company_id: Mapped[uuid.UUID] = _fk("companies.id")
    email: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    code_hash: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
