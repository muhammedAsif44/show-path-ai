"""The real work of creating and reading meetings. No HTTP code in here."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.livekit import LiveKitGateway
from showpath_api.logging import get_logger
from showpath_api.models import Meeting, Product
from showpath_api.schemas.meetings import MeetingCreate, MeetingCreated, MeetingOut

log = get_logger()


class ProductNotFoundError(Exception):
    pass


class MeetingNotFoundError(Exception):
    pass


async def create_meeting(
    session: AsyncSession, gateway: LiveKitGateway, data: MeetingCreate
) -> MeetingCreated:
    """Save the meeting, make the customer's token, send the AI agent into the room.

    If LiveKit fails, nothing is saved (the database change is rolled back).
    """
    product = await session.scalar(select(Product).where(Product.slug == data.product_slug))
    if product is None:
        raise ProductNotFoundError(data.product_slug)

    meeting_id = uuid.uuid4()
    meeting = Meeting(
        id=meeting_id,
        company_id=product.company_id,
        product_id=product.id,
        customer_name=data.customer_name,
        customer_email=str(data.customer_email),
        language=data.language,
        room_name=f"meeting-{meeting_id}",
    )
    session.add(meeting)
    await session.flush()  # writes the row inside the transaction, not saved for good yet

    try:
        token = gateway.create_join_token(
            identity=f"customer-{meeting_id}",  # no email or name in the identity
            name=data.customer_name,
            room_name=meeting.room_name,
        )
        await gateway.dispatch_agent(
            room_name=meeting.room_name,
            metadata={
                "meeting_id": str(meeting_id),
                "product_id": str(product.id),
                "language": data.language,
            },
        )
    except Exception:
        await session.rollback()
        raise

    await session.commit()
    log.info("meeting_created", meeting_id=str(meeting_id), company_id=str(product.company_id))
    return MeetingCreated(meeting_id=meeting_id, livekit_url=gateway.url, token=token)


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
            "room_name": meeting.room_name,
            "created_at": meeting.created_at,
            "ended_at": meeting.ended_at,
        }
    )
