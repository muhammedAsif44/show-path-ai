"""human join-in (handoffs), meeting transcripts, knowledge suggestions, transcript retention

Revision ID: 0012
Revises: 0011
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | Sequence[str] | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("handoffs", "transcript_lines", "knowledge_suggestions")


def _fk(column: str, target: str, nullable: bool = False) -> "sa.Column[Any]":
    return sa.Column(
        column,
        sa.UUID(),
        sa.ForeignKey(target, ondelete="SET NULL" if nullable else "CASCADE"),
        nullable=nullable,
        index=True,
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


def _text(name: str, default: str | None = "") -> "sa.Column[Any]":
    if default is None:
        return sa.Column(name, sa.Text(), nullable=False)
    return sa.Column(name, sa.Text(), server_default=default, nullable=False)


def upgrade() -> None:
    op.add_column(
        "companies",
        sa.Column("transcript_retention_days", sa.Integer(), server_default="90", nullable=False),
    )
    op.drop_constraint("ck_chunks_kind", "chunks", type_="check")
    op.create_check_constraint(
        "ck_chunks_kind", "chunks", "kind IN ('document', 'page_card', 'workflow', 'answer')"
    )
    op.create_table(
        "handoffs",
        sa.Column("id", sa.UUID(), primary_key=True),
        _fk("company_id", "companies.id"),
        _fk("meeting_id", "meetings.id"),
        _text("reason", None),
        _text("summary"),
        _text("last_question"),
        sa.Column("page_key", sa.Text(), nullable=True),
        _text("status", "requested"),
        _fk("staff_user_id", "users.id", nullable=True),
        _text("alert_error"),
        _created(),
        _when("joined_at", nullable=True),
        _when("ended_at", nullable=True),
        sa.CheckConstraint(
            "reason IN ('asked_for_person', 'not_answered', 'frustrated', "
            "'sensitive_topic', 'ai_tool', 'staff_joined')",
            name="ck_handoffs_reason",
        ),
        sa.CheckConstraint("status IN ('requested', 'joined', 'ended')", name="ck_handoffs_status"),
    )
    op.create_table(
        "transcript_lines",
        sa.Column("id", sa.UUID(), primary_key=True),
        _fk("company_id", "companies.id"),
        _fk("meeting_id", "meetings.id"),
        _text("speaker", None),
        _text("speaker_name"),
        _text("text", None),
        _when("spoken_at"),
        _created(),
        sa.CheckConstraint(
            "speaker IN ('customer', 'presenter', 'staff')", name="ck_transcript_speaker"
        ),
    )
    op.create_table(
        "knowledge_suggestions",
        sa.Column("id", sa.UUID(), primary_key=True),
        _fk("company_id", "companies.id"),
        _fk("product_id", "products.id"),
        _fk("meeting_id", "meetings.id", nullable=True),
        _text("question", None),
        _text("answer", None),
        _text("status", "pending"),
        _fk("created_by", "users.id", nullable=True),
        _fk("reviewed_by", "users.id", nullable=True),
        _fk("chunk_id", "chunks.id", nullable=True),
        _created(),
        _when("reviewed_at", nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')", name="ck_suggestions_status"
        ),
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
    op.execute("DELETE FROM chunks WHERE kind = 'answer'")
    op.drop_constraint("ck_chunks_kind", "chunks", type_="check")
    op.create_check_constraint(
        "ck_chunks_kind", "chunks", "kind IN ('document', 'page_card', 'workflow')"
    )
    op.drop_column("companies", "transcript_retention_days")
