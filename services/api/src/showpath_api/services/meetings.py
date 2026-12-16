"""The real work of creating and reading meetings. No HTTP code in here."""

import uuid
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.db.session import set_company
from showpath_api.livekit import LiveKitGateway
from showpath_api.logging import get_logger
from showpath_api.models import Invite, Meeting, PresenterSettings, Product
from showpath_api.schemas.meetings import MeetingCreate, MeetingCreated, MeetingOut
from showpath_api.services.invites import find_valid_invite
from showpath_api.services.progress import check_role, customer_for_email

log = get_logger()


class MeetingNotFoundError(Exception):
    pass


class MissingChoiceError(Exception):
    """The join form must include this field because the invite did not preset it."""

    def __init__(self, field: str) -> None:
        super().__init__(field)
        self.field = field


def _token_for(gateway: LiveKitGateway, meeting: Meeting) -> str:
    return gateway.create_join_token(
        identity=f"customer-{meeting.id}",  # no email or name in the identity
        name=meeting.customer_name,
        room_name=meeting.room_name,
    )


async def _open_meeting_for(session: AsyncSession, invite: Invite) -> Meeting | None:
    """A meeting from this invite that has not ended yet (the customer is rejoining)."""
    return await session.scalar(
        select(Meeting)
        .where(Meeting.invite_id == invite.id, Meeting.status != "ended")
        .order_by(Meeting.created_at.desc())
        .limit(1)
    )


async def _presenter_name(session: AsyncSession, invite: Invite) -> str:
    await set_company(session, invite.company_id)
    row = await session.get(PresenterSettings, invite.product_id)
    return row.name if row else "Maya"


async def create_meeting(
    session: AsyncSession, gateway: LiveKitGateway, data: MeetingCreate
) -> MeetingCreated:
    """Start (or rejoin) the meeting for an invite.

    New meeting: save it, make the customer's token, send the AI agent into the room.
    If LiveKit fails, nothing is saved (the database change is rolled back).
    Rejoin (connection dropped): same room, fresh token, the agent is NOT sent again.
    """
    invite = await find_valid_invite(session, data.invite_code)

    existing = await _open_meeting_for(session, invite)
    name = await _presenter_name(session, invite)
    mode: Literal["customer", "teach"] = "teach" if invite.kind == "teach" else "customer"
    if existing is not None:
        token = _token_for(gateway, existing)
        log.info("meeting_rejoined", meeting_id=str(existing.id), company_id=str(invite.company_id))
        return MeetingCreated(
            meeting_id=existing.id,
            livekit_url=gateway.url,
            token=token,
            mode=mode,
            presenter_name=name,
        )

    language = data.language or invite.language
    if language is None:
        raise MissingChoiceError("language")
    role = invite.role or data.role  # a role chosen by the company wins
    if role is None:
        raise MissingChoiceError("role")
    await check_role(session, invite.product_id, role)  # company was set by _presenter_name
    customer = await customer_for_email(
        session,
        invite.company_id,
        invite.customer_email,
        data.customer_name or invite.customer_name,
    )

    meeting_id = uuid.uuid4()
    meeting = Meeting(
        id=meeting_id,
        company_id=invite.company_id,
        product_id=invite.product_id,
        invite_id=invite.id,
        kind=mode,
        customer_name=data.customer_name or invite.customer_name,
        customer_email=invite.customer_email,  # always from the invite, never from the browser
        role=role,
        customer_id=customer.id,
        language=language,
        room_name=f"meeting-{meeting_id}",
    )
    session.add(meeting)
    await session.flush()  # written inside the transaction, not saved for good yet

    try:
        token = _token_for(gateway, meeting)
        await gateway.dispatch_agent(
            room_name=meeting.room_name,
            metadata={
                "meeting_id": str(meeting_id),
                "product_id": str(invite.product_id),
                "company_id": str(invite.company_id),
                "language": language,
                "role": role,
                **({"mode": mode} if mode == "teach" else {}),
            },
        )
    except Exception:
        await session.rollback()
        raise

    await session.commit()
    log.info("meeting_created", meeting_id=str(meeting_id), company_id=str(invite.company_id))
    return MeetingCreated(
        meeting_id=meeting_id,
        livekit_url=gateway.url,
        token=token,
        mode=mode,
        presenter_name=name,
    )


async def get_meeting(session: AsyncSession, meeting_id: uuid.UUID) -> MeetingOut:
    row = (
        await session.execute(
            select(Meeting, Product.slug)
            .join(Product, Product.id == Meeting.product_id)
            .where(Meeting.id == meeting_id)
        )
    ).first()
    if row is None:
        raise MeetingNotFoundError(str(meeting_id))
    meeting, slug = row
    return MeetingOut.model_validate(
        {
            "id": meeting.id,
            "status": meeting.status,
            "product_slug": slug,
            "language": meeting.language,
            "role": meeting.role,
            "room_name": meeting.room_name,
            "created_at": meeting.created_at,
            "ended_at": meeting.ended_at,
        }
    )
