"""Private endpoints for the AI agent. Protected by a service token (Authorization: Bearer ...).

Each request names a product; we find its company and set it, so Row-Level Security only lets
that company's knowledge through.
"""

import base64
import binascii
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from showpath_protocol import Workflow as WorkflowSchema
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.db.session import get_session, set_company
from showpath_api.insights.store import AskedQuestion, save_questions
from showpath_api.jobs import JobQueue, get_job_queue
from showpath_api.knowledge.embeddings import EmbeddingProvider, get_embedding_provider
from showpath_api.knowledge.pages import best_page, find_workflow
from showpath_api.knowledge.search import search
from showpath_api.knowledge.storage import Storage, get_storage
from showpath_api.models import (
    GuideEvent,
    Handoff,
    Meeting,
    MeetingRecap,
    PageCard,
    Product,
    StepAlert,
    TeachEvent,
    Workflow,
    WorkflowStep,
)
from showpath_api.routes.presenter import presenter_for
from showpath_api.schemas.admin import PresenterBody
from showpath_api.schemas.booking import MeetingEndBody
from showpath_api.schemas.internal import (
    CreatedResponse,
    GuideEventRequest,
    PageListResponse,
    PageMatchRequest,
    PageMatchResponse,
    RatingRequest,
    SearchRequest,
    SearchResponse,
    SearchResult,
    StepAlertRequest,
    UsageRequest,
)
from showpath_api.schemas.teach import TeachEventBody, TeachFinishBody
from showpath_api.security import require_internal_token
from showpath_api.teach.grouping import redact

router = APIRouter(
    prefix="/internal", tags=["internal"], dependencies=[Depends(require_internal_token)]
)

Session = Annotated[AsyncSession, Depends(get_session)]
Embedder = Annotated[EmbeddingProvider, Depends(get_embedding_provider)]


async def _scope(session: AsyncSession, product_id: uuid.UUID) -> Product:
    product = await session.get(Product, product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    await set_company(session, product.company_id)
    return product


@router.get("/products/{slug}")
async def product_by_slug(slug: str, session: Session) -> dict[str, str]:
    """A product found by its slug (the evals command takes a slug, the library needs the id)."""
    product = await session.scalar(select(Product).where(Product.slug == slug.strip().lower()))
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    return {"id": str(product.id), "name": product.name, "slug": product.slug}


@router.get("/presenter/{product_id}")
async def presenter_settings(product_id: uuid.UUID, session: Session) -> PresenterBody:
    """How the AI should look and talk for this product (admin panel settings)."""
    product = await _scope(session, product_id)
    return await presenter_for(session, product.id)


@router.post("/knowledge/search")
async def knowledge_search(
    body: SearchRequest, session: Session, embedder: Embedder
) -> SearchResponse:
    """Hybrid search over this product's documents, pages and tasks."""
    product = await _scope(session, body.product_id)
    hits = await search(session, embedder, product.id, body.question, body.limit)
    return SearchResponse(
        results=[
            SearchResult(
                kind=h.kind,
                heading=h.heading,
                text=h.text,
                score=h.score,
                similarity=h.similarity,
                source=h.source,
            )
            for h in hits
        ]
    )


@router.get("/workflows/{product_id}/{name}")
async def get_workflow(product_id: uuid.UUID, name: str, session: Session) -> dict[str, Any]:
    """One task with its ordered steps, in the protocol's Workflow format. Found by key or name."""
    product = await _scope(session, product_id)
    workflows = list(
        (await session.scalars(select(Workflow).where(Workflow.product_id == product.id))).all()
    )
    workflow = find_workflow(workflows, name)
    if workflow is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workflow not found")
    rows = (
        await session.execute(
            select(WorkflowStep, PageCard.key)
            .outerjoin(PageCard, PageCard.id == WorkflowStep.page_id)
            .where(WorkflowStep.workflow_id == workflow.id)
            .order_by(WorkflowStep.step_order)
        )
    ).all()
    body = {
        "id": workflow.key,
        "name": workflow.name,
        "description": workflow.description,
        "example_questions": workflow.example_questions,
        "steps": [
            {
                "id": step.key,
                "page_id": page_key or "unknown",
                "target": step.target,
                "narration": step.narration,
                "optional": step.optional,
            }
            for step, page_key in rows
        ],
    }
    return WorkflowSchema.model_validate(body).model_dump(mode="json", exclude_none=True)


@router.post("/pages/match")
async def match_page(body: PageMatchRequest, session: Session) -> PageMatchResponse:
    """The page card that best fits the customer's current address and headings."""
    if not body.url and not body.headings:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Send a url or headings")
    product = await _scope(session, body.product_id)
    pages = list(
        (await session.scalars(select(PageCard).where(PageCard.product_id == product.id))).all()
    )
    found = best_page(pages, body.url, body.headings)
    if found is None:
        return PageMatchResponse(match=None, score=None)
    page = found.page
    return PageMatchResponse(
        match={
            "key": page.key,
            "url_pattern": page.url_pattern,
            "title": page.title,
            "headings": page.headings,
            "description": page.description,
            "elements": page.elements,
        },
        score=found.score,
    )


@router.get("/pages/{product_id}")
async def list_pages(
    product_id: uuid.UUID, session: Session, limit: int = Query(default=8, ge=1, le=30)
) -> PageListResponse:
    """Page cards of a product (at most `limit`), used by the agent as the answer choices when it
    asks a vision model which page the customer is looking at."""
    product = await _scope(session, product_id)
    pages = (
        await session.scalars(
            select(PageCard)
            .where(PageCard.product_id == product.id)
            .order_by(PageCard.key)
            .limit(limit)
        )
    ).all()
    return PageListResponse(
        pages=[
            {
                "key": p.key,
                "title": p.title,
                "headings": p.headings,
                "description": p.description,
                "elements": p.elements,
                "menu_path": p.menu_path,
            }
            for p in pages
        ]
    )


# The same alert (same workflow, step and reason) is stored once per hour, so a broken step does not
# fill the admin list with one row per meeting.
ALERT_DEDUPE = timedelta(hours=1)


@router.post("/step-alerts", status_code=status.HTTP_201_CREATED)
async def create_step_alert(body: StepAlertRequest, session: Session) -> CreatedResponse:
    """The agent could not follow a step. Saved so the admin can fix the workflow."""
    product = await _scope(session, body.product_id)
    workflow = await session.scalar(
        select(Workflow).where(Workflow.product_id == product.id, Workflow.key == body.workflow)
    )
    if workflow is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workflow not found")
    recent = await session.scalar(
        select(StepAlert).where(
            StepAlert.workflow_id == workflow.id,
            StepAlert.step_id == body.step_id,
            StepAlert.reason == body.reason,
            StepAlert.created_at > datetime.now(UTC) - ALERT_DEDUPE,
        )
    )
    if recent is not None:
        return CreatedResponse(id=recent.id)
    alert = StepAlert(
        company_id=product.company_id,
        product_id=product.id,
        workflow_id=workflow.id,
        step_id=body.step_id,
        reason=body.reason,
    )
    session.add(alert)
    await session.commit()
    return CreatedResponse(id=alert.id)


@router.post("/guide-events", status_code=status.HTTP_201_CREATED)
async def create_guide_event(body: GuideEventRequest, session: Session) -> CreatedResponse:
    """One thing that happened while guiding (arrow shown, click, wrong click, done ...)."""
    product = await _scope(session, body.product_id)
    meeting = await session.get(Meeting, body.meeting_id)
    if meeting is None or meeting.product_id != product.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Meeting not found")
    event = GuideEvent(
        company_id=product.company_id,
        product_id=product.id,
        meeting_id=meeting.id,
        kind=body.kind,
        workflow=body.workflow,
        step_id=body.step_id,
        detail=body.detail,
    )
    session.add(event)
    await session.commit()
    return CreatedResponse(id=event.id)


async def _teach_meeting(
    session: AsyncSession, product_id: uuid.UUID, meeting_id: uuid.UUID
) -> Meeting:
    """Only teach sessions may be recorded."""
    product = await _scope(session, product_id)
    meeting = await session.get(Meeting, meeting_id)
    if meeting is None or meeting.product_id != product.id or meeting.kind != "teach":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Teach session not found")
    return meeting


@router.post("/teach/events", status_code=status.HTTP_204_NO_CONTENT)
async def teach_event(
    body: TeachEventBody, session: Session, storage: Annotated[Storage, Depends(get_storage)]
) -> None:
    meeting = await _teach_meeting(session, body.product_id, body.meeting_id)
    data = dict(body.data)
    if body.kind == "speech":
        data = {"text": redact(str(data.get("text") or ""))[:1000]}
    event = TeachEvent(
        id=uuid.uuid4(),
        company_id=meeting.company_id,
        meeting_id=meeting.id,
        kind=body.kind,
        data=data,
    )
    if body.screenshot_b64 and body.kind == "snapshot":
        try:
            picture = base64.b64decode(body.screenshot_b64, validate=True)
        except binascii.Error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Bad screenshot") from None
        if not picture.startswith(b"\xff\xd8\xff"):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Bad screenshot")
        key = f"{meeting.company_id}/{meeting.product_id}/teach/{meeting.id}/{event.id}.jpg"
        await storage.put(key, picture, "image/jpeg")
        event.screenshot_key = key
    session.add(event)
    await session.commit()


@router.post("/teach/finish", status_code=status.HTTP_202_ACCEPTED)
async def teach_finish(
    body: TeachFinishBody, session: Session, queue: Annotated[JobQueue, Depends(get_job_queue)]
) -> None:
    """The expert left: write the drafts in the background."""
    meeting = await _teach_meeting(session, body.product_id, body.meeting_id)
    meeting.build_status, meeting.build_error = "building", ""
    company_id = meeting.company_id
    await session.commit()
    await queue.enqueue_build(body.meeting_id, company_id)


@router.post("/meetings/{meeting_id}/end", status_code=status.HTTP_202_ACCEPTED)
async def end_meeting(
    meeting_id: uuid.UUID,
    body: MeetingEndBody,
    session: Session,
    queue: Annotated[JobQueue, Depends(get_job_queue)],
) -> None:
    """The meeting is over: mark it ended, keep the questions (blurred) and queue the recap."""
    product = await _scope(session, body.product_id)
    meeting = await session.get(Meeting, meeting_id)
    if meeting is None or meeting.product_id != product.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Meeting not found")
    if meeting.status != "ended":
        meeting.status, meeting.ended_at = "ended", datetime.now(UTC)
    # A person was asked for (or joined) and the meeting is over: the handoff is over too.
    await session.execute(
        update(Handoff)
        .where(Handoff.meeting_id == meeting.id, Handoff.status.in_(("requested", "joined")))
        .values(status="ended", ended_at=datetime.now(UTC))
    )
    if meeting.kind == "teach":
        await session.commit()
        return
    recap = await session.get(MeetingRecap, meeting.id)
    if recap is None:
        recap = MeetingRecap(meeting_id=meeting.id, company_id=meeting.company_id)
        session.add(recap)
    recap.questions = [
        {"question": redact(q.question)[:500], "answer": redact(q.answer)[:1000]}
        for q in body.questions
    ]
    await save_questions(
        session,
        meeting,
        [AskedQuestion(q.question, q.page, q.answered) for q in body.questions],
    )
    company_id = meeting.company_id
    await session.commit()
    await queue.enqueue_recap(meeting_id, company_id)


@router.post("/meetings/{meeting_id}/rating", status_code=status.HTTP_204_NO_CONTENT)
async def save_rating(meeting_id: uuid.UUID, body: RatingRequest, session: Session) -> None:
    """The customer rated the meeting (1 to 5 stars, optional comment)."""
    product = await _scope(session, body.product_id)
    meeting = await session.get(Meeting, meeting_id)
    if meeting is None or meeting.product_id != product.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Meeting not found")
    meeting.rating = body.stars
    meeting.rating_comment = " ".join(redact(body.comment).split())[:500]
    await session.commit()


@router.post("/meetings/{meeting_id}/usage", status_code=status.HTTP_204_NO_CONTENT)
async def save_usage(meeting_id: uuid.UUID, body: UsageRequest, session: Session) -> None:
    """What the meeting used, for cost tracking."""
    product = await _scope(session, body.product_id)
    meeting = await session.get(Meeting, meeting_id)
    if meeting is None or meeting.product_id != product.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Meeting not found")
    meeting.usage = body.usage
    await session.commit()
