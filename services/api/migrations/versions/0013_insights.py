"""insights: questions, groups, job runs, ratings, human hours, step alert "fixed" mark

Revision ID: 0013
Revises: 0012
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | Sequence[str] | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("question_groups", "insight_questions", "insight_runs")


def _fk(column: str, target: str, nullable: bool = False, ondelete: str = "CASCADE") -> Any:
    return sa.Column(
        column,
        sa.UUID(),
        sa.ForeignKey(target, ondelete=ondelete),
        nullable=nullable,
        index=True,
    )


def _when(name: str) -> Any:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.text("clock_timestamp()"),
        nullable=False,
    )


def upgrade() -> None:
    op.add_column("meetings", sa.Column("rating", sa.SmallInteger(), nullable=True))
    op.add_column(
        "meetings", sa.Column("rating_comment", sa.Text(), server_default="", nullable=False)
    )
    op.create_check_constraint(
        "ck_meetings_rating", "meetings", "rating IS NULL OR (rating BETWEEN 1 AND 5)"
    )
    op.add_column(
        "companies",
        sa.Column("human_onboarding_hours", sa.Float(), server_default="2", nullable=False),
    )
    op.add_column(
        "step_alerts", sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_table(
        "question_groups",
        sa.Column("id", sa.UUID(), primary_key=True),
        _fk("company_id", "companies.id", ondelete="NO ACTION"),
        _fk("product_id", "products.id", ondelete="NO ACTION"),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        _when("updated_at"),
        sa.CheckConstraint("kind IN ('topic', 'gap')", name="ck_question_groups_kind"),
    )
    op.create_table(
        "insight_questions",
        sa.Column("id", sa.UUID(), primary_key=True),
        _fk("company_id", "companies.id", ondelete="NO ACTION"),
        _fk("product_id", "products.id", ondelete="NO ACTION"),
        _fk("meeting_id", "meetings.id"),
        sa.Column(
            "asked_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
            index=True,
        ),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("page_key", sa.Text(), nullable=True),
        sa.Column("answered", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("group_id", sa.UUID(), sa.ForeignKey("question_groups.id", ondelete="SET NULL")),
        sa.Column(
            "gap_group_id", sa.UUID(), sa.ForeignKey("question_groups.id", ondelete="SET NULL")
        ),
    )
    op.create_table(
        "insight_runs",
        sa.Column("id", sa.UUID(), primary_key=True),
        _fk("company_id", "companies.id", ondelete="NO ACTION"),
        _fk("product_id", "products.id", ondelete="NO ACTION"),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("note", sa.Text(), server_default="", nullable=False),
        _when("ran_at"),
    )
    match = "company_id = nullif(current_setting('app.company_id', true), '')::uuid"
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY company_isolation ON {table} USING ({match}) WITH CHECK ({match})"
        )


def downgrade() -> None:
    op.drop_table("insight_runs")
    op.drop_table("insight_questions")
    op.drop_table("question_groups")
    op.drop_column("step_alerts", "resolved_at")
    op.drop_column("companies", "human_onboarding_hours")
    op.drop_constraint("ck_meetings_rating", "meetings", type_="check")
    op.drop_column("meetings", "rating_comment")
    op.drop_column("meetings", "rating")
