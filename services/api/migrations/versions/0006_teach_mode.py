"""teach mode: meeting kind, recorded events, drafts

Revision ID: 0006
Revises: 0005
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _fk(column: str, target: str) -> "sa.Column[Any]":
    return sa.Column(
        column, sa.UUID(), sa.ForeignKey(target, ondelete="CASCADE"), nullable=False, index=True
    )


def _text(name: str, default: str) -> "sa.Column[Any]":
    return sa.Column(name, sa.Text(), server_default=default, nullable=False)


def upgrade() -> None:
    for table in ("invites", "meetings"):
        op.add_column(table, _text("kind", "customer"))
        op.create_check_constraint(f"ck_{table}_kind", table, "kind IN ('customer', 'teach')")
    # "" = not built yet | building | ready | failed
    op.add_column("meetings", _text("build_status", ""))
    op.add_column("meetings", _text("build_error", ""))
    op.execute("CREATE SEQUENCE teach_events_seq")
    op.create_table(
        "teach_events",
        sa.Column("id", sa.UUID(), primary_key=True),
        _fk("company_id", "companies.id"),
        _fk("meeting_id", "meetings.id"),
        sa.Column(
            "seq",
            sa.Integer(),
            server_default=sa.text("nextval('teach_events_seq')"),
            nullable=False,
        ),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("data", postgresql.JSONB(), nullable=False),
        sa.Column("screenshot_key", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_table(
        "drafts",
        sa.Column("id", sa.UUID(), primary_key=True),
        _fk("company_id", "companies.id"),
        _fk("product_id", "products.id"),
        _fk("meeting_id", "meetings.id"),
        sa.Column("kind", sa.Text(), nullable=False),
        _text("status", "draft"),
        sa.Column("data", postgresql.JSONB(), nullable=False),
        _text("note", ""),
        sa.Column("screenshot_key", sa.Text(), nullable=True),
        sa.Column("position", sa.Integer(), server_default="0", nullable=False),
        sa.CheckConstraint("kind IN ('page', 'workflow')", name="ck_drafts_kind"),
        sa.CheckConstraint("status IN ('draft', 'accepted', 'published')", name="ck_drafts_status"),
    )
    op.execute("GRANT USAGE ON SEQUENCE teach_events_seq TO showpath_app")
    match = "company_id = nullif(current_setting('app.company_id', true), '')::uuid"
    for table in ("teach_events", "drafts"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY company_isolation ON {table} USING ({match}) WITH CHECK ({match})"
        )


def downgrade() -> None:
    op.drop_table("drafts")
    op.drop_table("teach_events")
    op.execute("DROP SEQUENCE teach_events_seq")
    op.drop_column("meetings", "build_error")
    op.drop_column("meetings", "build_status")
    for table in ("meetings", "invites"):
        op.drop_constraint(f"ck_{table}_kind", table)
        op.drop_column(table, "kind")
