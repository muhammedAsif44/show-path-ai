"""roles, learning plans, customers and their progress

Revision ID: 0010
Revises: 0009
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | Sequence[str] | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("roles", "plans", "plan_items", "customers", "customer_progress")


def _id() -> "sa.Column[Any]":
    return sa.Column("id", sa.UUID(), primary_key=True)


def _fk(column: str, target: str, unique: bool = False) -> "sa.Column[Any]":
    return sa.Column(
        column,
        sa.UUID(),
        sa.ForeignKey(target, ondelete="CASCADE"),
        nullable=False,
        index=not unique,
        unique=unique,
    )


def _time(name: str = "created_at") -> "sa.Column[Any]":
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.text("clock_timestamp()"),
        nullable=False,
    )


def upgrade() -> None:
    op.create_table(
        "roles",
        _id(),
        _fk("company_id", "companies.id"),
        _fk("product_id", "products.id"),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        _time(),
        sa.UniqueConstraint("product_id", "key", name="uq_roles_product_key"),
    )
    op.create_table(
        "plans",
        _id(),
        _fk("company_id", "companies.id"),
        _fk("product_id", "products.id"),
        _fk("role_id", "roles.id", unique=True),
        _time(),
    )
    op.create_table(
        "plan_items",
        _id(),
        _fk("company_id", "companies.id"),
        _fk("plan_id", "plans.id"),
        _fk("workflow_id", "workflows.id"),
        sa.Column("position", sa.Integer(), nullable=False),
        _time(),
    )
    op.create_table(
        "customers",
        _id(),
        _fk("company_id", "companies.id"),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        _time(),
        sa.UniqueConstraint("company_id", "email", name="uq_customers_company_email"),
    )
    op.create_table(
        "customer_progress",
        _id(),
        _fk("company_id", "companies.id"),
        _fk("customer_id", "customers.id"),
        _fk("plan_item_id", "plan_items.id"),
        sa.Column("state", sa.Text(), nullable=False),
        _time("updated_at"),
        sa.UniqueConstraint("customer_id", "plan_item_id", name="uq_progress_customer_item"),
        sa.CheckConstraint("state IN ('todo', 'taught', 'done')", name="ck_progress_state"),
    )
    op.add_column(
        "meetings",
        sa.Column(
            "customer_id",
            sa.UUID(),
            sa.ForeignKey("customers.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    match = "company_id = nullif(current_setting('app.company_id', true), '')::uuid"
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY company_isolation ON {table} USING ({match}) WITH CHECK ({match})"
        )
    # Every product that already exists gets the three roles invites used until now.
    op.execute(
        """
        INSERT INTO roles (id, company_id, product_id, key, name)
        SELECT gen_random_uuid(), p.company_id, p.id, r.key, r.name
        FROM products p
        CROSS JOIN (VALUES ('accountant', 'Accountant'), ('sales', 'Sales'), ('admin', 'Admin'))
            AS r(key, name)
        """
    )


def downgrade() -> None:
    op.drop_column("meetings", "customer_id")
    for table in reversed(TABLES):
        op.drop_table(table)
