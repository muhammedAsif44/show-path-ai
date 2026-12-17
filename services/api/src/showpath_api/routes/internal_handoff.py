"""Private endpoints the AI agent uses for human join-in and transcripts (service token).

- POST /internal/meetings/{id}/handoffs        the AI asks for a person (queues the team alert)
- POST /internal/meetings/{id}/handoff-state   a team member joined, or the handoff ended
- POST /internal/meetings/{id}/transcript      a batch of spoken/typed lines (text only)
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.db.session import get_session, set_company
from showpath_api.jobs import JobQueue, get_job_queue
from showpath_api.models import Handoff, Meeting, Product, User
from showpath_api.schemas.handoffs import (
    HandoffCreate,
    HandoffCreated,
    HandoffStateBody,
    MeetingLiveBody,
    TranscriptBatch,
)
from showpath_api.security import require_internal_token
from showpath_api.services.transcripts import save_lines
from showpath_api.teach.grouping import redact

router = APIRouter(
    prefix="/internal", tags=["internal"], dependencies=[Depends(require_internal_token)]
)

Session = Annotated[AsyncSession, Depends(get_session)]
Queue = Annotated[JobQueue, Depends(get_job_queue)]
OPEN = ("requested", "joined")
STAFF_PREFIX = "staff-"


async def _meeting(session: AsyncSession, product_id: uuid.UUID, meeting_id: uuid.UUID) -> Meeting:
    product = await session.get(Product, product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    await set_company(session, product.company_id)
    meeting = await session.get(Meeting, meeting_id)
    if meeting is None or meeting.product_id != product.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Meeting not found")
    return meeting


async def _open_handoff(session: AsyncSession, meeting_id: uuid.UUID) -> Handoff | None:
    return await session.scalar(
        select(Handoff)
        .where(Handoff.meeting_id == meeting_id, Handoff.status.in_(OPEN))
        .order_by(Handoff.created_at.desc())
        .limit(1)
    )


def staff_user_id(identity: str | None) -> uuid.UUID | None:
    """Staff join with identity "staff-<user id>" (see routes/handoffs.py)."""
    if not identity or not identity.startswith(STAFF_PREFIX):
        return None
    try:
        return uuid.UUID(identity.removeprefix(STAFF_PREFIX).split(":", 1)[0])
    except ValueError:
        return None


@router.post("/meetings/{meeting_id}/live", status_code=status.HTTP_204_NO_CONTENT)
async def meeting_live(meeting_id: uuid.UUID, body: MeetingLiveBody, session: Session) -> None:
    """The AI joined and the customer is there: the meeting shows on the Live meetings page."""
    meeting = await _meeting(session, body.product_id, meeting_id)
    if meeting.status == "created":
        meeting.status = "live"
        await session.commit()


@router.post("/meetings/{meeting_id}/handoffs", status_code=status.HTTP_201_CREATED)
async def create_handoff(
    meeting_id: uuid.UUID, body: HandoffCreate, session: Session, queue: Queue, response: Response
) -> HandoffCreated:
    """The AI asks for a person. One open handoff per meeting: a second ask returns the first."""
    meeting = await _meeting(session, body.product_id, meeting_id)
    existing = await _open_handoff(session, meeting.id)
    if existing is not None:
        response.status_code = status.HTTP_200_OK
        return HandoffCreated(handoff_id=existing.id, already_open=True)
    # The last lines, blurred. The alert job turns them into a short AI summary.
    conversation = "\n".join(
        f"{line.speaker}: {' '.join(redact(line.text).split())}" for line in body.recent[-12:]
    )
    handoff = Handoff(
        company_id=meeting.company_id,
        meeting_id=meeting.id,
        reason=body.reason,
        summary=conversation,
        last_question=" ".join(redact(body.last_question).split())[:1000],
        page_key=body.page_key,
    )
    session.add(handoff)
    await session.flush()
    handoff_id, company_id = handoff.id, meeting.company_id
    await session.commit()
    await queue.enqueue_handoff(handoff_id, company_id)
    return HandoffCreated(handoff_id=handoff_id)


@router.post("/meetings/{meeting_id}/handoff-state", status_code=status.HTTP_204_NO_CONTENT)
async def handoff_state(meeting_id: uuid.UUID, body: HandoffStateBody, session: Session) -> None:
    meeting = await _meeting(session, body.product_id, meeting_id)
    handoff = await _open_handoff(session, meeting.id)
    now = datetime.now(UTC)
    if body.state == "joined":
        if handoff is None:  # staff joined from Live meetings without being asked
            handoff = Handoff(
                company_id=meeting.company_id,
                meeting_id=meeting.id,
                reason="staff_joined",
                summary="",
            )
            session.add(handoff)
        handoff.status, handoff.joined_at = "joined", now
        user_id = staff_user_id(body.staff_identity)
        if user_id is not None and await session.get(User, user_id) is not None:
            handoff.staff_user_id = user_id
    elif handoff is not None:
        handoff.status, handoff.ended_at = "ended", now
    await session.commit()


@router.post("/meetings/{meeting_id}/transcript", status_code=status.HTTP_204_NO_CONTENT)
async def save_transcript(meeting_id: uuid.UUID, body: TranscriptBatch, session: Session) -> None:
    meeting = await _meeting(session, body.product_id, meeting_id)
    lines = [
        (
            line.speaker,
            line.name,
            line.text,
            datetime.fromtimestamp(line.at_ms / 1000, UTC),
        )
        for line in body.lines
    ]
    await save_lines(session, meeting, lines)
    await session.commit()
