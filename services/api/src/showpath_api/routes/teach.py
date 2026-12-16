"""Teach mode in the admin panel: start a session, review the drafts, publish."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.db.session import set_company
from showpath_api.jobs import JobQueue, get_job_queue
from showpath_api.knowledge.embeddings import EmbeddingProvider, get_embedding_provider
from showpath_api.knowledge.images import image_response
from showpath_api.knowledge.pages import find_workflow, url_score
from showpath_api.knowledge.reindex import index_page
from showpath_api.knowledge.storage import Storage, get_storage
from showpath_api.models import Draft, Meeting, PageCard, Product, TeachEvent, Workflow
from showpath_api.routes.pages import make_key
from showpath_api.routes.workflows import _save as save_workflow
from showpath_api.schemas.admin import StepBody, WorkflowBody
from showpath_api.schemas.invites import InviteCreate
from showpath_api.schemas.teach import (
    DraftOut,
    DraftPage,
    DraftUpdate,
    DraftWorkflow,
    PublishResult,
    TeachSession,
    TeachStarted,
)
from showpath_api.security import (
    KNOWLEDGE_WRITERS,
    Config,
    Db,
    Member,
    owned_product,
    require_role,
)
from showpath_api.services import invites as invites_service

router = APIRouter(prefix="/products/{product_id}", tags=["teach"])

Writer = Annotated[Member, Depends(require_role(*KNOWLEDGE_WRITERS))]
Queue = Annotated[JobQueue, Depends(get_job_queue)]
Embedder = Annotated[EmbeddingProvider, Depends(get_embedding_provider)]
Files = Annotated[Storage, Depends(get_storage)]


@router.post("/teach", status_code=status.HTTP_201_CREATED)
async def start_session(
    product_id: uuid.UUID, member: Writer, session: Db, settings: Config
) -> TeachStarted:
    """A personal link for the signed-in expert. The meeting it opens only listens and records."""
    product = await owned_product(session, product_id, member)
    data = InviteCreate(
        product_slug=product.slug,
        customer_name=member.name or "Expert",
        customer_email=member.email,
        role="admin",
        language="en",
        expires_in_days=1,
    )
    invite = await invites_service.create_invite(session, settings, data, kind="teach")
    return TeachStarted(join_url=invite.join_url)


async def _meeting(session: AsyncSession, product: Product, meeting_id: uuid.UUID) -> Meeting:
    meeting = await session.get(Meeting, meeting_id)
    if meeting is None or meeting.product_id != product.id or meeting.kind != "teach":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Teach session not found")
    return meeting


@router.get("/teach")
async def list_sessions(product_id: uuid.UUID, member: Writer, session: Db) -> list[TeachSession]:
    product = await owned_product(session, product_id, member)
    rows = await session.execute(
        select(Meeting, func.count(TeachEvent.id))
        .outerjoin(TeachEvent, TeachEvent.meeting_id == Meeting.id)
        .where(Meeting.product_id == product.id, Meeting.kind == "teach")
        .group_by(Meeting.id)
        .order_by(Meeting.created_at.desc())
        .limit(20)
    )
    return [
        TeachSession(
            meeting_id=m.id,
            expert=m.customer_name,
            created_at=m.created_at,
            build_status=m.build_status,
            build_error=m.build_error,
            events=count,
        )
        for m, count in rows
    ]


@router.post("/teach/{meeting_id}/build", status_code=status.HTTP_202_ACCEPTED)
async def build(
    product_id: uuid.UUID, meeting_id: uuid.UUID, member: Writer, session: Db, queue: Queue
) -> None:
    product = await owned_product(session, product_id, member)
    meeting = await _meeting(session, product, meeting_id)
    meeting.build_status, meeting.build_error = "building", ""
    company_id = product.company_id
    await session.commit()
    await queue.enqueue_build(meeting_id, company_id)


def _out(d: Draft) -> DraftOut:
    return DraftOut.model_validate(
        {
            "id": d.id,
            "kind": d.kind,
            "status": d.status,
            "data": d.data,
            "note": d.note,
            "has_screenshot": bool(d.screenshot_key),
        }
    )


async def _drafts(session: AsyncSession, product_id: uuid.UUID) -> list[Draft]:
    rows = await session.scalars(
        select(Draft)
        .where(Draft.product_id == product_id, Draft.status != "published")
        .order_by(Draft.meeting_id, Draft.position)
    )
    return list(rows.all())


async def _draft(session: AsyncSession, product_id: uuid.UUID, draft_id: uuid.UUID) -> Draft:
    draft = await session.get(Draft, draft_id)
    if draft is None or draft.product_id != product_id or draft.status == "published":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Draft not found")
    return draft


@router.get("/drafts")
async def list_drafts(product_id: uuid.UUID, member: Writer, session: Db) -> list[DraftOut]:
    await owned_product(session, product_id, member)
    return [_out(d) for d in await _drafts(session, product_id)]


@router.put("/drafts/{draft_id}")
async def update_draft(
    product_id: uuid.UUID, draft_id: uuid.UUID, body: DraftUpdate, member: Writer, session: Db
) -> DraftOut:
    """Edit and/or accept one draft. Nothing reaches customers until Publish."""
    await owned_product(session, product_id, member)
    draft = await _draft(session, product_id, draft_id)
    model = DraftPage if draft.kind == "page" else DraftWorkflow
    try:
        draft.data = model.model_validate(body.data).model_dump(exclude_none=True)
    except ValidationError as error:
        first = error.errors()[0]
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"{first['loc'][-1]}: {first['msg']}"
        ) from None
    draft.status = body.status
    out = _out(draft)
    await session.commit()
    return out


@router.delete("/drafts/{draft_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_draft(
    product_id: uuid.UUID, draft_id: uuid.UUID, member: Writer, session: Db
) -> None:
    await owned_product(session, product_id, member)
    await session.delete(await _draft(session, product_id, draft_id))
    await session.commit()


@router.get("/drafts/{draft_id}/screenshot")
async def draft_screenshot(
    product_id: uuid.UUID, draft_id: uuid.UUID, member: Writer, session: Db, storage: Files
) -> Response:
    await owned_product(session, product_id, member)
    draft = await _draft(session, product_id, draft_id)
    return await image_response(storage, draft.screenshot_key)


def _card_for(cards: list[PageCard], url: str) -> PageCard | None:
    best = max(cards, key=lambda c: url_score(c.url_pattern, url), default=None)
    return best if best and url_score(best.url_pattern, url) >= 0.9 else None


async def _publish_page(
    session: AsyncSession,
    embedder: EmbeddingProvider,
    product: Product,
    cards: list[PageCard],
    draft: Draft,
) -> None:
    data = DraftPage.model_validate(draft.data)
    card = _card_for(cards, data.url_pattern)
    new = [e.model_dump(exclude_none=True) for e in data.elements]
    if card is None:
        card = PageCard(
            id=uuid.uuid4(),
            company_id=product.company_id,
            product_id=product.id,
            key=make_key(data.title, {c.key for c in cards}),
            url_pattern=data.url_pattern,
            title=data.title,
            headings=list(data.headings),
            description=data.description,
            elements=new,
        )
        cards.append(card)
    else:
        # Keep what a person already wrote or marked; add new buttons, fill empty texts.
        merged = {e["name"]: e for e in card.elements}
        for element in new:
            old = merged.get(element["name"], {})
            purpose = element.get("purpose") or old.get("purpose", "")
            merged[element["name"]] = {**element, **old, "purpose": purpose}
        card.elements = list(merged.values())
        card.description = data.description or card.description
        card.headings = list(dict.fromkeys([*card.headings, *data.headings]))[:30]
    card.screenshot_key = card.screenshot_key or draft.screenshot_key
    session.add(card)
    await session.flush()
    await index_page(session, embedder, card)


@router.post("/publish")
async def publish(
    product_id: uuid.UUID, member: Writer, session: Db, embedder: Embedder
) -> PublishResult:
    """Move the ACCEPTED drafts into the knowledge the AI uses. Pages first, then tasks."""
    product = await owned_product(session, product_id, member)
    accepted = [d for d in await _drafts(session, product_id) if d.status == "accepted"]
    cards = list(
        (await session.scalars(select(PageCard).where(PageCard.product_id == product_id))).all()
    )
    done_pages, done_flows, skipped = 0, 0, []
    for draft in (d for d in accepted if d.kind == "page"):
        await _publish_page(session, embedder, product, cards, draft)
        draft.status = "published"
        done_pages += 1
    for draft in (d for d in accepted if d.kind == "workflow"):
        data = DraftWorkflow.model_validate(draft.data)
        steps = []
        for step in data.steps:
            card = _card_for(cards, step.page_url)
            if card is not None:
                steps.append(
                    StepBody(
                        page_id=card.id,
                        target=step.target,
                        narration=step.narration,
                        optional=step.optional,
                    )
                )
        if len(steps) != len(data.steps):
            skipped.append(f"{data.name}: accept the page draft it needs first")
            continue
        flows = list(
            (await session.scalars(select(Workflow).where(Workflow.product_id == product_id))).all()
        )
        flow = find_workflow(flows, data.name) or Workflow(
            id=uuid.uuid4(),
            company_id=product.company_id,
            product_id=product.id,
            key=make_key(data.name, {f.key for f in flows}),
        )
        body = WorkflowBody(
            name=data.name,
            description=data.description,
            example_questions=data.example_questions,
            steps=steps,
        )
        await save_workflow(session, embedder, product, flow, body)
        draft.status = "published"
        done_flows += 1
    await session.commit()
    await set_company(session, product.company_id)
    return PublishResult(pages=done_pages, workflows=done_flows, skipped=skipped)
