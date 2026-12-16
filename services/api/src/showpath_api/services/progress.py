"""Roles, learning plans and each customer's progress. No HTTP code in here.

How progress moves between meetings:
1. The customer is recognised by email (one Customer row per company and email).
2. Each plan item they work on gets one CustomerProgress row: todo -> taught -> done.
3. When they join again, plan_for() reads those rows, so the agent starts at the first
   item that is not done yet.

Callers must have set the company (set_company) first: every table here has Row-Level Security.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.db.session import set_company
from showpath_api.models import (
    Customer,
    CustomerProgress,
    Meeting,
    Plan,
    PlanItem,
    Role,
    Workflow,
)

# Used when a product has no roles yet (and added to every new product).
DEFAULT_ROLES = (("accountant", "Accountant"), ("sales", "Sales"), ("admin", "Admin"))
# "other" is always allowed: it means "not sure", and the AI then asks the customer.
UNKNOWN_ROLE = "other"
STATES = ("todo", "taught", "done")
_RANK = {state: n for n, state in enumerate(STATES)}


class UnknownRoleError(ValueError):
    """The role is not one of this product's roles."""


@dataclass
class ItemView:
    id: uuid.UUID
    workflow: str  # the workflow key, which the agent uses to start the guide
    title: str
    state: str  # todo | taught | done


@dataclass
class PlanView:
    role: str | None
    role_name: str | None
    roles: list[tuple[str, str]]
    items: list[ItemView]


async def role_options(session: AsyncSession, product_id: uuid.UUID) -> list[tuple[str, str]]:
    """(key, name) of the product's roles, in the order they were made."""
    rows = (
        await session.execute(
            select(Role.key, Role.name)
            .where(Role.product_id == product_id)
            .order_by(Role.created_at, Role.key)
        )
    ).all()
    return [(key, name) for key, name in rows] or list(DEFAULT_ROLES)


async def check_role(session: AsyncSession, product_id: uuid.UUID, role: str | None) -> None:
    if role is None or role == UNKNOWN_ROLE:
        return
    if role not in {key for key, _ in await role_options(session, product_id)}:
        raise UnknownRoleError(role)


async def add_default_roles(
    session: AsyncSession, company_id: uuid.UUID, product_id: uuid.UUID
) -> None:
    await set_company(session, company_id)
    for key, name in DEFAULT_ROLES:
        session.add(Role(company_id=company_id, product_id=product_id, key=key, name=name))


async def customer_for_email(
    session: AsyncSession, company_id: uuid.UUID, email: str, name: str
) -> Customer:
    """One Customer per company and email (lower case), made the first time we see them."""
    email = email.strip().lower()
    customer = await session.scalar(
        select(Customer).where(Customer.company_id == company_id, Customer.email == email)
    )
    if customer is None:
        customer = Customer(company_id=company_id, email=email, name=name)
        session.add(customer)
        await session.flush()
    return customer


async def customer_for(session: AsyncSession, meeting: Meeting) -> Customer:
    """The meeting's customer. Meetings made before plans existed get linked here."""
    if meeting.customer_id is not None:
        found = await session.get(Customer, meeting.customer_id)
        if found is not None:
            return found
    customer = await customer_for_email(
        session, meeting.company_id, meeting.customer_email, meeting.customer_name
    )
    meeting.customer_id = customer.id
    return customer


async def plan_items(session: AsyncSession, role: Role) -> list[tuple[PlanItem, Workflow]]:
    rows = (
        await session.execute(
            select(PlanItem, Workflow)
            .join(Plan, Plan.id == PlanItem.plan_id)
            .join(Workflow, Workflow.id == PlanItem.workflow_id)
            .where(Plan.role_id == role.id)
            .order_by(PlanItem.position)
        )
    ).all()
    return [(item, workflow) for item, workflow in rows]


async def plan_for(session: AsyncSession, meeting: Meeting) -> PlanView:
    """The meeting's plan with this customer's state for each item."""
    roles = await role_options(session, meeting.product_id)
    role = None
    if meeting.role and meeting.role != UNKNOWN_ROLE:
        role = await session.scalar(
            select(Role).where(Role.product_id == meeting.product_id, Role.key == meeting.role)
        )
    if role is None:
        return PlanView(role=None, role_name=None, roles=roles, items=[])
    customer = await customer_for(session, meeting)
    rows = await plan_items(session, role)
    saved = {
        p.plan_item_id: p.state
        for p in await session.scalars(
            select(CustomerProgress).where(
                CustomerProgress.customer_id == customer.id,
                CustomerProgress.plan_item_id.in_([item.id for item, _ in rows]),
            )
        )
    }
    items = [
        ItemView(id=item.id, workflow=wf.key, title=wf.name, state=saved.get(item.id, "todo"))
        for item, wf in rows
    ]
    return PlanView(role=role.key, role_name=role.name, roles=roles, items=items)


async def save_state(
    session: AsyncSession, meeting: Meeting, plan_item_id: uuid.UUID, state: str
) -> str:
    """Save one item's state. It never goes backwards: done stays done. Returns the saved state."""
    customer = await customer_for(session, meeting)
    row = await session.scalar(
        select(CustomerProgress).where(
            CustomerProgress.customer_id == customer.id,
            CustomerProgress.plan_item_id == plan_item_id,
        )
    )
    if row is None:
        row = CustomerProgress(
            company_id=meeting.company_id,
            customer_id=customer.id,
            plan_item_id=plan_item_id,
            state=state,
        )
        session.add(row)
    elif _RANK[state] > _RANK[row.state]:
        row.state = state
        row.updated_at = datetime.now(UTC)
    return row.state
