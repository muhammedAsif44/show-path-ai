"""Learning plans: one checklist of tasks per type of customer, and each customer's progress.

- Role: a type of customer of one product, e.g. "accountant" (Accountant).
- Plan: the checklist for one role (one plan per role).
- PlanItem: one task in the checklist, in order, linked to a published workflow.
- Customer: one person, found by email, so progress follows them from meeting to meeting.
- CustomerProgress: how far one customer is with one plan item (todo, taught, done).

All tables carry company_id and are protected by Row-Level Security.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from showpath_api.db.base import Base


def _id() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _fk(target: str) -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True), ForeignKey(target, ondelete="CASCADE"), nullable=False, index=True
    )


def _now() -> Mapped[datetime]:
    return mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.clock_timestamp()
    )


class Role(Base):
    __tablename__ = "roles"
    __table_args__ = (UniqueConstraint("product_id", "key", name="uq_roles_product_key"),)

    id: Mapped[uuid.UUID] = _id()
    company_id: Mapped[uuid.UUID] = _fk("companies.id")
    product_id: Mapped[uuid.UUID] = _fk("products.id")
    key: Mapped[str] = mapped_column(Text, nullable=False)  # e.g. "accountant"
    name: Mapped[str] = mapped_column(Text, nullable=False)  # e.g. "Accountant"
    created_at: Mapped[datetime] = _now()


class Plan(Base):
    __tablename__ = "plans"

    id: Mapped[uuid.UUID] = _id()
    company_id: Mapped[uuid.UUID] = _fk("companies.id")
    product_id: Mapped[uuid.UUID] = _fk("products.id")
    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("roles.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    created_at: Mapped[datetime] = _now()


class PlanItem(Base):
    __tablename__ = "plan_items"

    id: Mapped[uuid.UUID] = _id()
    company_id: Mapped[uuid.UUID] = _fk("companies.id")
    plan_id: Mapped[uuid.UUID] = _fk("plans.id")
    workflow_id: Mapped[uuid.UUID] = _fk("workflows.id")
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = _now()


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (UniqueConstraint("company_id", "email", name="uq_customers_company_email"),)

    id: Mapped[uuid.UUID] = _id()
    company_id: Mapped[uuid.UUID] = _fk("companies.id")
    email: Mapped[str] = mapped_column(Text, nullable=False)  # always lower case
    name: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = _now()


class CustomerProgress(Base):
    __tablename__ = "customer_progress"
    __table_args__ = (
        UniqueConstraint("customer_id", "plan_item_id", name="uq_progress_customer_item"),
    )

    id: Mapped[uuid.UUID] = _id()
    company_id: Mapped[uuid.UUID] = _fk("companies.id")
    customer_id: Mapped[uuid.UUID] = _fk("customers.id")
    plan_item_id: Mapped[uuid.UUID] = _fk("plan_items.id")
    state: Mapped[str] = mapped_column(Text, nullable=False)  # todo | taught | done
    updated_at: Mapped[datetime] = _now()
