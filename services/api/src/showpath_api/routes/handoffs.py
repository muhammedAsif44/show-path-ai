"""Admin panel: live meetings, staff join, transcripts, knowledge suggestions, company settings.

Who may do what:
- owner, admin, support: see live meetings, join one, read transcripts, suggest an answer
- owner, admin, editor:   review suggestions (approve = becomes searchable knowledge)
- owner, admin:           change how long transcripts are kept
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.handoff.alert import REASONS
from showpath_api.knowledge.answers import add_answer, remove_answer
from showpath_api.knowledge.embeddings import EmbeddingProvider, get_embedding_provider
from showpath_api.livekit import LiveKitError, LiveKitGateway, get_livekit_gateway
from showpath_api.models import Company, Handoff, KnowledgeSuggestion, Meeting, User
from showpath_api.schemas.handoffs import (
    CompanySettings,
    CompanySettingsUpdate,
    HandoffRow,
    LiveMeeting,
    StaffJoin,
    SuggestionCreate,
    SuggestionEdit,
    SuggestionRow,
    TranscriptLineOut,
    TranscriptView,
)
from showpath_api.security import (
    EVERYONE,
    KNOWLEDGE_WRITERS,
    MANAGERS,
    MEETING_VIEWERS,
    Config,
    Db,
    Member,
    owned_product,
    require_role,
)
from showpath_api.services.transcripts import lines_for
from showpath_api.teach.grouping import redact

router = APIRouter(prefix="/products/{product_id}", tags=["handoffs"])
company = APIRouter(prefix="/company", tags=["company"])

Viewer = Annotated[Member, Depends(require_role(*MEETING_VIEWERS))]
Writer = Annotated[Member, Depends(require_role(*KNOWLEDGE_WRITERS))]
Manager = Annotated[Member, Depends(require_role(*MANAGERS))]
Reader = Annotated[Member, Depends(require_role(*EVERYONE))]
Gateway = Annotated[LiveKitGateway, Depends(get_livekit_gateway)]
Embedder = Annotated[EmbeddingProvider, Depends(get_embedding_provider)]

# A meeting the agent marked "live" but never ended (agent crash) stops showing after this long.
LIVE_MAX_AGE = timedelta(hours=4)


async def _meeting(session: AsyncSession, product_id: uuid.UUID, meeting_id: uuid.UUID) -> Meeting:
    meeting = await session.get(Meeting, meeting_id)
    if meeting is None or meeting.product_id != product_id or meeting.kind != "customer":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Meeting not found")
    return meeting


async def _handoff_row(session: AsyncSession, handoff: Handoff) -> HandoffRow:
    staff = await session.get(User, handoff.staff_user_id) if handoff.staff_user_id else None
    return HandoffRow(
        id=handoff.id,
        reason=handoff.reason,
        reason_text=REASONS.get(handoff.reason, handoff.reason),
        summary=handoff.summary,
        last_question=handoff.last_question,
        page_key=handoff.page_key,
        status=handoff.status,
        staff_name=staff.name if staff else None,
        alert_error=handoff.alert_error,
        created_at=handoff.created_at,
    )


@router.get("/live")
async def live_meetings(product_id: uuid.UUID, member: Viewer, session: Db) -> list[LiveMeeting]:
    await owned_product(session, product_id, member)
    meetings = list(
        await session.scalars(
            select(Meeting)
            .where(
                Meeting.product_id == product_id,
                Meeting.kind == "customer",
                Meeting.status == "live",
                Meeting.created_at > datetime.now(UTC) - LIVE_MAX_AGE,
            )
            .order_by(Meeting.created_at.desc())
        )
    )
    result: list[LiveMeeting] = []
    for meeting in meetings:
        handoff = await session.scalar(
            select(Handoff)
            .where(Handoff.meeting_id == meeting.id)
            .order_by(Handoff.created_at.desc())
            .limit(1)
        )
        result.append(
            LiveMeeting(
                id=meeting.id,
                customer_name=meeting.customer_name,
                role=meeting.role,
                language=meeting.language,
                created_at=meeting.created_at,
                handoff=await _handoff_row(session, handoff) if handoff else None,
            )
        )
    # Meetings that asked for a person come first.
    result.sort(key=lambda m: not (m.handoff and m.handoff.status == "requested"))
    return result


@router.post("/meetings/{meeting_id}/join")
async def join_meeting(
    product_id: uuid.UUID,
    meeting_id: uuid.UUID,
    member: Viewer,
    session: Db,
    gateway: Gateway,
    settings: Config,
) -> StaffJoin:
    """A pass for this team member into the SAME LiveKit room as the customer and the AI."""
    await owned_product(session, product_id, member)
    meeting = await _meeting(session, product_id, meeting_id)
    if meeting.status == "ended" or member.user_id is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This meeting has ended")
    try:
        token = gateway.create_staff_token(
            identity=f"staff-{member.user_id}",
            name=member.name or "Support",
            room_name=meeting.room_name,
        )
    except LiveKitError:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "The meeting service is not available"
        ) from None
    fragment = urlencode({"token": token, "url": gateway.url, "name": meeting.customer_name})
    return StaffJoin(join_url=f"{settings.meet_base_url.rstrip('/')}/staff#{fragment}")


@router.get("/meetings/{meeting_id}/handoffs")
async def meeting_handoffs(
    product_id: uuid.UUID, meeting_id: uuid.UUID, member: Viewer, session: Db
) -> list[HandoffRow]:
    await owned_product(session, product_id, member)
    meeting = await _meeting(session, product_id, meeting_id)
    rows = await session.scalars(
        select(Handoff).where(Handoff.meeting_id == meeting.id).order_by(Handoff.created_at)
    )
    return [await _handoff_row(session, h) for h in rows]


@router.get("/meetings/{meeting_id}/transcript")
async def transcript(
    product_id: uuid.UUID, meeting_id: uuid.UUID, member: Viewer, session: Db
) -> TranscriptView:
    await owned_product(session, product_id, member)
    meeting = await _meeting(session, product_id, meeting_id)
    owner = await session.get(Company, meeting.company_id)
    return TranscriptView(
        meeting_id=meeting.id,
        customer_name=meeting.customer_name,
        retention_days=owner.transcript_retention_days if owner else 0,
        lines=[
            TranscriptLineOut.model_validate(line, from_attributes=True)
            for line in await lines_for(session, meeting.id)
        ],
    )


def _suggestion_row(s: KnowledgeSuggestion) -> SuggestionRow:
    return SuggestionRow.model_validate(s, from_attributes=True)


async def _suggestion(
    session: AsyncSession, product_id: uuid.UUID, suggestion_id: uuid.UUID
) -> KnowledgeSuggestion:
    suggestion = await session.get(KnowledgeSuggestion, suggestion_id)
    if suggestion is None or suggestion.product_id != product_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Suggestion not found")
    return suggestion


@router.get("/suggestions")
async def list_suggestions(
    product_id: uuid.UUID,
    member: Reader,  # support members suggest, editors review: both see the list
    session: Db,
    state: Annotated[str, Query(pattern="^(pending|approved|rejected)$")] = "pending",
) -> list[SuggestionRow]:
    await owned_product(session, product_id, member)
    rows = await session.scalars(
        select(KnowledgeSuggestion)
        .where(KnowledgeSuggestion.product_id == product_id, KnowledgeSuggestion.status == state)
        .order_by(KnowledgeSuggestion.created_at.desc())
        .limit(200)
    )
    return [_suggestion_row(s) for s in rows]


@router.post("/suggestions", status_code=status.HTTP_201_CREATED)
async def create_suggestion(
    product_id: uuid.UUID, body: SuggestionCreate, member: Viewer, session: Db
) -> SuggestionRow:
    """'Add to knowledge' on a staff answer: waits for review, not searchable yet."""
    product = await owned_product(session, product_id, member)
    if body.meeting_id is not None:
        await _meeting(session, product_id, body.meeting_id)
    suggestion = KnowledgeSuggestion(
        company_id=product.company_id,
        product_id=product.id,
        meeting_id=body.meeting_id,
        question=redact(body.question).strip(),
        answer=redact(body.answer).strip(),
        created_by=member.user_id,
    )
    session.add(suggestion)
    await session.flush()
    await session.refresh(suggestion)  # before commit: the company setting ends at commit
    row = _suggestion_row(suggestion)
    await session.commit()
    return row


@router.put("/suggestions/{suggestion_id}")
async def edit_suggestion(
    product_id: uuid.UUID,
    suggestion_id: uuid.UUID,
    body: SuggestionEdit,
    member: Writer,
    session: Db,
    embedder: Embedder,
) -> SuggestionRow:
    await owned_product(session, product_id, member)
    suggestion = await _suggestion(session, product_id, suggestion_id)
    suggestion.question, suggestion.answer = (
        redact(body.question).strip(),
        redact(body.answer).strip(),
    )
    if suggestion.status == "approved":  # keep the searchable copy the same as the text
        await add_answer(session, embedder, suggestion)
    await session.flush()
    await session.refresh(suggestion)
    row = _suggestion_row(suggestion)
    await session.commit()
    return row


@router.post("/suggestions/{suggestion_id}/approve")
async def approve_suggestion(
    product_id: uuid.UUID,
    suggestion_id: uuid.UUID,
    member: Writer,
    session: Db,
    embedder: Embedder,
) -> SuggestionRow:
    """Approved = the AI can find this answer in its knowledge search from now on."""
    await owned_product(session, product_id, member)
    suggestion = await _suggestion(session, product_id, suggestion_id)
    await add_answer(session, embedder, suggestion)
    suggestion.status, suggestion.reviewed_by = "approved", member.user_id
    suggestion.reviewed_at = datetime.now(UTC)
    await session.flush()
    await session.refresh(suggestion)
    row = _suggestion_row(suggestion)
    await session.commit()
    return row


@router.post("/suggestions/{suggestion_id}/reject")
async def reject_suggestion(
    product_id: uuid.UUID, suggestion_id: uuid.UUID, member: Writer, session: Db
) -> SuggestionRow:
    await owned_product(session, product_id, member)
    suggestion = await _suggestion(session, product_id, suggestion_id)
    await remove_answer(session, suggestion)
    suggestion.status, suggestion.reviewed_by = "rejected", member.user_id
    suggestion.reviewed_at = datetime.now(UTC)
    await session.flush()
    await session.refresh(suggestion)
    row = _suggestion_row(suggestion)
    await session.commit()
    return row


async def _company(session: AsyncSession, member: Member) -> Company:
    found = await session.get(Company, member.company_id) if member.company_id else None
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Company not found")
    return found


@company.get("/settings")
async def read_settings(member: Reader, session: Db) -> CompanySettings:
    return CompanySettings.model_validate(await _company(session, member), from_attributes=True)


@company.put("/settings")
async def save_settings(
    body: CompanySettingsUpdate, member: Manager, session: Db
) -> CompanySettings:
    found = await _company(session, member)
    if body.transcript_retention_days is not None:
        found.transcript_retention_days = body.transcript_retention_days
    if body.human_onboarding_hours is not None:
        found.human_onboarding_hours = body.human_onboarding_hours
    await session.commit()
    return CompanySettings.model_validate(found, from_attributes=True)
