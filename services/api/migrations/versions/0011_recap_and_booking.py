"""booking (availability, bookings), meeting recaps, and invites that open at a set time

Revision ID: 0011
Revises: 0010
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011"
down_revision: str | Sequence[str] | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("availability", "bookings", "meeting_recaps")


def _fk(column: str, target: str, primary: bool = False) -> "sa.Column[Any]":
    return sa.Column(
        column,
        sa.UUID(),
        sa.ForeignKey(target, ondelete="CASCADE"),
        nullable=False,
        primary_key=primary,
        index=not primary,
    )


def _when(name: str, nullable: bool = False) -> "sa.Column[Any]":
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _created() -> "sa.Column[Any]":
    return sa.Column(
        "created_at",
        sa.DateTime(timezone=True),
        server_default=sa.text("clock_timestamp()"),
        nullable=False,
    )


def _flag(name: str) -> "sa.Column[Any]":
    return sa.Column(name, sa.Boolean(), server_default="false", nullable=False)


def upgrade() -> None:
    op.add_column("invites", _when("starts_at", nullable=True))
    op.create_table(
        "availability",
        _fk("product_id", "products.id", primary=True),
        _fk("company_id", "companies.id"),
        sa.Column("timezone", sa.Text(), server_default="Asia/Kolkata", nullable=False),
        sa.Column("slot_minutes", sa.Integer(), server_default="30", nullable=False),
        sa.Column("weekly", postgresql.JSONB(), server_default="{}", nullable=False),
    )
    op.create_table(
        "bookings",
        sa.Column("id", sa.UUID(), primary_key=True),
        _fk("company_id", "companies.id"),
        _fk("product_id", "products.id"),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        _when("starts_at"),
        _when("ends_at"),
        sa.Column("status", sa.Text(), server_default="pending", nullable=False),
        sa.Column("code_hash", sa.Text(), nullable=False),
        _when("code_expires_at"),
        sa.Column("code_tries", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "invite_id",
            sa.UUID(),
            sa.ForeignKey("invites.id", ondelete="SET NULL"),
            nullable=True,
            index=True,
        ),
        _flag("reminded_24h"),
        _flag("reminded_15m"),
        _created(),
        sa.CheckConstraint(
            "status IN ('pending', 'confirmed', 'cancelled')", name="ck_bookings_status"
        ),
    )
    op.create_index(
        "uq_bookings_confirmed_slot",
        "bookings",
        ["product_id", "starts_at"],
        unique=True,
        postgresql_where=sa.text("status = 'confirmed'"),
    )
    op.create_table(
        "meeting_recaps",
        _fk("meeting_id", "meetings.id", primary=True),
        _fk("company_id", "companies.id"),
        sa.Column("questions", postgresql.JSONB(), server_default="[]", nullable=False),
        _when("sent_at", nullable=True),
        sa.Column("error", sa.Text(), server_default="", nullable=False),
        _created(),
    )
    match = "company_id = nullif(current_setting('app.company_id', true), '')::uuid"
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY company_isolation ON {table} USING ({match}) WITH CHECK ({match})"
        )


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_table(table)
    op.drop_column("invites", "starts_at")
