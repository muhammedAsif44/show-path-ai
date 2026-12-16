"""test questions, test runs, and the "go live" switch

Revision ID: 0007
Revises: 0006
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: str | Sequence[str] | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _fk(column: str, target: str) -> "sa.Column[Any]":
    return sa.Column(
        column, sa.UUID(), sa.ForeignKey(target, ondelete="CASCADE"), nullable=False, index=True
    )


def _created() -> "sa.Column[Any]":
    return sa.Column(
        "created_at",
        sa.DateTime(timezone=True),
        server_default=sa.text("clock_timestamp()"),
        nullable=False,
    )


def _text(name: str, default: str) -> "sa.Column[Any]":
    return sa.Column(name, sa.Text(), server_default=default, nullable=False)


def _flag(name: str, default: str) -> "sa.Column[Any]":
    return sa.Column(name, sa.Boolean(), server_default=default, nullable=False)


def upgrade() -> None:
    # Products that already exist stay live; new ones must pass the test first.
    op.add_column("products", _flag("is_live", "true"))
    op.alter_column("products", "is_live", server_default="false")
    op.create_table(
        "eval_questions",
        sa.Column("id", sa.UUID(), primary_key=True),
        _fk("company_id", "companies.id"),
        _fk("product_id", "products.id"),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("workflow", sa.Text(), nullable=True),
        sa.Column("facts", postgresql.ARRAY(sa.Text()), server_default="{}", nullable=False),
        _flag("not_sure", "false"),
        _created(),
    )
    op.create_table(
        "eval_runs",
        sa.Column("id", sa.UUID(), primary_key=True),
        _fk("company_id", "companies.id"),
        _fk("product_id", "products.id"),
        _text("status", "queued"),
        _flag("passed", "false"),
        sa.Column("scores", postgresql.JSONB(), server_default="[]", nullable=False),
        sa.Column("failures", postgresql.JSONB(), server_default="[]", nullable=False),
        _text("error", ""),
        _created(),
    )
    match = "company_id = nullif(current_setting('app.company_id', true), '')::uuid"
    for table in ("eval_questions", "eval_runs"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY company_isolation ON {table} USING ({match}) WITH CHECK ({match})"
        )


def downgrade() -> None:
    op.drop_table("eval_runs")
    op.drop_table("eval_questions")
    op.drop_column("products", "is_live")
