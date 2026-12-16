"""Share: customer join links, and the list of meetings."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from showpath_api.models import Meeting
from showpath_api.schemas.admin import CustomerInviteBody, MeetingRow
from showpath_api.schemas.invites import InviteCreate, InviteCreated
from showpath_api.security import (
    MANAGERS,
    MEETING_VIEWERS,
    Config,
    Db,
    Member,
    owned_product,
    require_role,
)
from showpath_api.services import invites as invites_service
from showpath_api.services.progress import UnknownRoleError

router = APIRouter(prefix="/products/{product_id}", tags=["share"])

Manager = Annotated[Member, Depends(require_role(*MANAGERS))]
Viewer = Annotated[Member, Depends(require_role(*MEETING_VIEWERS))]


@router.post("/invites", status_code=status.HTTP_201_CREATED)
async def create_customer_invite(
    product_id: uuid.UUID,
    body: CustomerInviteBody,
    member: Manager,
    session: Db,
    settings: Config,
) -> InviteCreated:
    product = await owned_product(session, product_id, member)
    data = InviteCreate(product_slug=product.slug, **body.model_dump())
    try:
        return await invites_service.create_invite(session, settings, data)
    except invites_service.NotLiveError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from None
    except UnknownRoleError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown role") from None


@router.get("/meetings")
async def list_meetings(product_id: uuid.UUID, member: Viewer, session: Db) -> list[MeetingRow]:
    await owned_product(session, product_id, member)
    rows = await session.scalars(
        select(Meeting)
        .where(
            Meeting.product_id == product_id,
            Meeting.company_id == member.company_id,
            Meeting.kind == "customer",
        )
        .order_by(Meeting.created_at.desc())
        .limit(100)
    )
    return [MeetingRow.model_validate(m, from_attributes=True) for m in rows]
