"""Learning plans: the admin builds one checklist per role; the agent reads and saves progress."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.db.session import get_session, set_company
from showpath_api.models import Meeting, Plan, PlanItem, Product, Role, Workflow
from showpath_api.plans_ai import draft_plan
from showpath_api.schemas.plans import (
    DraftOut,
    MeetingPlan,
    PlanBody,
    PlanItemOut,
    ProgressBody,
    RoleBody,
    RoleOut,
    SetRoleBody,
)
from showpath_api.security import (
    EVERYONE,
    KNOWLEDGE_WRITERS,
    Db,
    Member,
    owned_product,
    require_internal_token,
    require_role,
)
from showpath_api.services import progress
from showpath_api.teach.llm import DraftError

router = APIRouter(prefix="/products/{product_id}/roles", tags=["plans"])
agent = APIRouter(
    prefix="/internal/meetings", tags=["internal"], dependencies=[Depends(require_internal_token)]
)

Reader = Annotated[Member, Depends(require_role(*EVERYONE))]
Writer = Annotated[Member, Depends(require_role(*KNOWLEDGE_WRITERS))]
Session = Annotated[AsyncSession, Depends(get_session)]


async def _role(session: AsyncSession, product_id: uuid.UUID, role_id: uuid.UUID) -> Role:
    role = await session.get(Role, role_id)
    if role is None or role.product_id != product_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Role not found")
    return role


@router.get("")
async def list_roles(product_id: uuid.UUID, member: Reader, session: Db) -> list[RoleOut]:
    await owned_product(session, product_id, member)
    counts = (
        select(Plan.role_id, func.count(PlanItem.id).label("n"))
        .join(PlanItem, PlanItem.plan_id == Plan.id)
        .group_by(Plan.role_id)
        .subquery()
    )
    rows = (
        await session.execute(
            select(Role, counts.c.n)
            .outerjoin(counts, counts.c.role_id == Role.id)
            .where(Role.product_id == product_id)
            .order_by(Role.created_at, Role.key)
        )
    ).all()
    return [RoleOut(id=r.id, key=r.key, name=r.name, items=n or 0) for r, n in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
async def add_role(product_id: uuid.UUID, body: RoleBody, member: Writer, session: Db) -> RoleOut:
    product = await owned_product(session, product_id, member)
    if body.key == progress.UNKNOWN_ROLE:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "'other' is kept for 'not sure'")
    role = Role(company_id=product.company_id, product_id=product.id, **body.model_dump())
    session.add(role)
    try:
        await session.commit()
    except IntegrityError:
        raise HTTPException(status.HTTP_409_CONFLICT, "This role already exists") from None
    return RoleOut(id=role.id, key=role.key, name=role.name, items=0)


@router.delete("/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_role(
    product_id: uuid.UUID, role_id: uuid.UUID, member: Writer, session: Db
) -> None:
    await owned_product(session, product_id, member)
    await session.delete(await _role(session, product_id, role_id))
    await session.commit()


@router.get("/{role_id}/plan")
async def get_plan(
    product_id: uuid.UUID, role_id: uuid.UUID, member: Reader, session: Db
) -> list[PlanItemOut]:
    await owned_product(session, product_id, member)
    role = await _role(session, product_id, role_id)
    return [
        PlanItemOut(id=item.id, workflow_id=wf.id, workflow_key=wf.key, title=wf.name)
        for item, wf in await progress.plan_items(session, role)
    ]


@router.put("/{role_id}/plan")
async def save_plan(
    product_id: uuid.UUID, role_id: uuid.UUID, body: PlanBody, member: Writer, session: Db
) -> list[PlanItemOut]:
    """Replace the checklist. Tasks that stay keep their row, so customers keep their progress."""
    product = await owned_product(session, product_id, member)
    role = await _role(session, product_id, role_id)
    if len(set(body.workflow_ids)) != len(body.workflow_ids):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A task is in the list twice")
    found = set(
        await session.scalars(
            select(Workflow.id).where(
                Workflow.product_id == product.id, Workflow.id.in_(body.workflow_ids)
            )
        )
    )
    if found != set(body.workflow_ids):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown task in the list")
    plan = await session.scalar(select(Plan).where(Plan.role_id == role.id))
    if plan is None:
        plan = Plan(company_id=product.company_id, product_id=product.id, role_id=role.id)
        session.add(plan)
        await session.flush()
    existing = {
        item.workflow_id: item
        for item in await session.scalars(select(PlanItem).where(PlanItem.plan_id == plan.id))
    }
    for position, workflow_id in enumerate(body.workflow_ids):
        item = existing.pop(workflow_id, None)
        if item is None:
            session.add(
                PlanItem(
                    company_id=product.company_id,
                    plan_id=plan.id,
                    workflow_id=workflow_id,
                    position=position,
                )
            )
        else:
            item.position = position
    for removed in existing.values():
        await session.delete(removed)
    await session.commit()
    return await get_plan(product_id, role_id, member, session)


@router.post("/{role_id}/plan/draft")
async def draft(product_id: uuid.UUID, role_id: uuid.UUID, member: Writer, session: Db) -> DraftOut:
    """The AI suggests a checklist from the product's tasks. Not saved: the admin reviews it."""
    product = await owned_product(session, product_id, member)
    role = await _role(session, product_id, role_id)
    workflows = list(
        (
            await session.scalars(
                select(Workflow).where(Workflow.product_id == product.id).order_by(Workflow.key)
            )
        ).all()
    )
    if not workflows:
        raise HTTPException(status.HTTP_409_CONFLICT, "Add or publish some tasks first")
    try:
        picked = await draft_plan(product.name, role.name, workflows)
    except DraftError as error:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(error)) from None
    return DraftOut(workflow_ids=[w.id for w, _ in picked], reasons=[why for _, why in picked])


# --- the agent ---


async def _meeting(session: AsyncSession, product_id: uuid.UUID, meeting_id: uuid.UUID) -> Meeting:
    product = await session.get(Product, product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    await set_company(session, product.company_id)
    meeting = await session.get(Meeting, meeting_id)
    if meeting is None or meeting.product_id != product.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Meeting not found")
    return meeting


async def _plan_out(session: AsyncSession, meeting: Meeting) -> MeetingPlan:
    view = await progress.plan_for(session, meeting)
    await session.commit()  # plan_for may link the meeting to its customer
    return MeetingPlan.model_validate(
        {
            "role": view.role,
            "role_name": view.role_name,
            "roles": [{"key": k, "name": n} for k, n in view.roles],
            "items": [vars(i) for i in view.items],
        }
    )


@agent.get("/{meeting_id}/plan")
async def meeting_plan(
    meeting_id: uuid.UUID, product_id: uuid.UUID, session: Session
) -> MeetingPlan:
    """The customer's plan with their saved progress (from earlier meetings too)."""
    return await _plan_out(session, await _meeting(session, product_id, meeting_id))


@agent.put("/{meeting_id}/role")
async def set_meeting_role(
    meeting_id: uuid.UUID, body: SetRoleBody, session: Session
) -> MeetingPlan:
    """The customer told the AI their role."""
    meeting = await _meeting(session, body.product_id, meeting_id)
    try:
        await progress.check_role(session, meeting.product_id, body.role)
    except progress.UnknownRoleError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown role") from None
    meeting.role = body.role
    return await _plan_out(session, meeting)


@agent.put("/{meeting_id}/progress/{item_id}")
async def save_progress(
    meeting_id: uuid.UUID, item_id: uuid.UUID, body: ProgressBody, session: Session
) -> dict[str, str]:
    meeting = await _meeting(session, body.product_id, meeting_id)
    item = await session.get(PlanItem, item_id)
    plan = await session.get(Plan, item.plan_id) if item else None
    if item is None or plan is None or plan.product_id != meeting.product_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Plan item not found")
    state = await progress.save_state(session, meeting, item.id, body.state)
    await session.commit()
    return {"state": state}
