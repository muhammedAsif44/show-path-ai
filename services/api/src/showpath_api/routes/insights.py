"""Admin panel: Insights (what customers ask, where they get lost, what the AI could not answer).

Everyone in the company may look. Owner, admin and editor may mark an outdated step as fixed.
Owner and admin may start a refresh.
"""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import update

from showpath_api.config import Settings, get_settings
from showpath_api.insights import metrics
from showpath_api.jobs import JobQueue, get_job_queue
from showpath_api.models import Company, StepAlert
from showpath_api.schemas.insights import (
    ConfusingPage,
    KnowledgeGap,
    OutdatedStep,
    Overview,
    Refresh,
    RoleProgress,
    TopQuestions,
)
from showpath_api.security import (
    EVERYONE,
    KNOWLEDGE_WRITERS,
    MANAGERS,
    Db,
    Member,
    owned_product,
    require_role,
)

router = APIRouter(prefix="/products/{product_id}/insights", tags=["insights"])

Reader = Annotated[Member, Depends(require_role(*EVERYONE))]
Writer = Annotated[Member, Depends(require_role(*KNOWLEDGE_WRITERS))]
Manager = Annotated[Member, Depends(require_role(*MANAGERS))]
Queue = Annotated[JobQueue, Depends(get_job_queue)]
Config = Annotated[Settings, Depends(get_settings)]

MAX_DAYS = 366


def day_range(start: date | None, end: date | None) -> tuple[date, date]:
    """Default: the last 30 days up to today. Refuses backwards or very long ranges."""
    last = end or datetime.now(UTC).date()
    first = start or last - timedelta(days=29)
    if first > last:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "start is after end")
    if (last - first).days >= MAX_DAYS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose at most one year")
    return first, last


Start = Annotated[date | None, Query()]
End = Annotated[date | None, Query()]


@router.get("/overview")
async def overview(
    product_id: uuid.UUID, member: Reader, session: Db, settings: Config, start: Start = None,
    end: End = None,
) -> Overview:  # fmt: skip
    product = await owned_product(session, product_id, member)
    first, last = day_range(start, end)
    company = await session.get(Company, product.company_id)
    assert company is not None
    return await metrics.overview(session, settings, company, product.id, first, last)


@router.get("/questions")
async def questions(
    product_id: uuid.UUID, member: Reader, session: Db, start: Start = None, end: End = None
) -> TopQuestions:
    product = await owned_product(session, product_id, member)
    first, last = day_range(start, end)
    return await metrics.top_questions(session, product.id, first, last)


@router.get("/pages")
async def pages(
    product_id: uuid.UUID, member: Reader, session: Db, start: Start = None, end: End = None
) -> list[ConfusingPage]:
    product = await owned_product(session, product_id, member)
    first, last = day_range(start, end)
    return await metrics.confusing_pages(session, product.id, first, last)


@router.get("/gaps")
async def gaps(
    product_id: uuid.UUID, member: Reader, session: Db, start: Start = None, end: End = None
) -> list[KnowledgeGap]:
    product = await owned_product(session, product_id, member)
    first, last = day_range(start, end)
    return await metrics.knowledge_gaps(session, product.id, first, last)


@router.get("/outdated")
async def outdated(product_id: uuid.UUID, member: Reader, session: Db) -> list[OutdatedStep]:
    product = await owned_product(session, product_id, member)
    return await metrics.outdated_steps(session, product.id)


@router.post("/outdated/{alert_id}/resolve", status_code=status.HTTP_204_NO_CONTENT)
async def resolve(product_id: uuid.UUID, alert_id: uuid.UUID, member: Writer, session: Db) -> None:
    """Mark a step as fixed: every open alert of the same step leaves the list."""
    product = await owned_product(session, product_id, member)
    alert = await session.get(StepAlert, alert_id)
    if alert is None or alert.product_id != product.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Alert not found")
    await session.execute(
        update(StepAlert)
        .where(
            StepAlert.workflow_id == alert.workflow_id,
            StepAlert.step_id == alert.step_id,
            StepAlert.resolved_at.is_(None),
        )
        .values(resolved_at=datetime.now(UTC))
    )
    await session.commit()


@router.get("/plans")
async def plans(product_id: uuid.UUID, member: Reader, session: Db) -> list[RoleProgress]:
    product = await owned_product(session, product_id, member)
    return await metrics.plan_progress(session, product.id)


@router.post("/refresh", status_code=status.HTTP_202_ACCEPTED)
async def refresh(product_id: uuid.UUID, member: Manager, session: Db, queue: Queue) -> Refresh:
    """Group the questions now instead of waiting for the night. Runs in the background."""
    product = await owned_product(session, product_id, member)
    company_id = product.company_id
    await queue.enqueue_insights(product.id, company_id)
    return Refresh()
