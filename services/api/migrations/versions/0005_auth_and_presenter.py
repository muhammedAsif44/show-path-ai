"""staff accounts and presenter settings

Revision ID: 0005
Revises: 0004
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROLE_CHECK = "role IN ('owner', 'admin', 'editor', 'support')"


def _fk(column: str, target: str, **kw: Any) -> "sa.Column[Any]":
    return sa.Column(column, sa.UUID(), sa.ForeignKey(target, ondelete="CASCADE"), **kw)


def _text(name: str, default: str) -> "sa.Column[Any]":
    return sa.Column(name, sa.Text(), server_default=default, nullable=False)


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("email", sa.Text(), nullable=False, unique=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_table(
        "memberships",
        _fk("user_id", "users.id", primary_key=True),
        _fk("company_id", "companies.id", primary_key=True),
        sa.Column("role", sa.Text(), nullable=False),
        sa.CheckConstraint(ROLE_CHECK, name="ck_memberships_role"),
    )
    op.create_table(
        "user_sessions",
        sa.Column("token_hash", sa.Text(), primary_key=True),
        _fk("user_id", "users.id", nullable=False, index=True),
        _fk("company_id", "companies.id", nullable=False, index=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "team_invites",
        sa.Column("id", sa.UUID(), primary_key=True),
        _fk("company_id", "companies.id", nullable=False, index=True),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("code_hash", sa.Text(), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(ROLE_CHECK, name="ck_team_invites_role"),
    )
    op.create_table(
        "presenter_settings",
        _fk("product_id", "products.id", primary_key=True),
        sa.Column(
            "company_id", sa.UUID(), sa.ForeignKey("companies.id"), nullable=False, index=True
        ),
        _text("name", "Maya"),
        _text("avatar", "none"),
        _text("voice", ""),
        sa.Column("languages", postgresql.ARRAY(sa.Text()), server_default="{en}", nullable=False),
        _text("greeting", ""),
        _text("tone", "friendly"),
        _text("arrow_color", "#FF6B4A"),
        _text("booking_url", ""),
        sa.CheckConstraint("tone IN ('friendly', 'formal')", name="ck_presenter_tone"),
    )
    match = "company_id = nullif(current_setting('app.company_id', true), '')::uuid"
    op.execute("ALTER TABLE presenter_settings ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE presenter_settings FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY company_isolation ON presenter_settings "
        f"USING ({match}) WITH CHECK ({match})"
    )


def downgrade() -> None:
    for table in ("presenter_settings", "team_invites", "user_sessions", "memberships", "users"):
        op.drop_table(table)
