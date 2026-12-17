"""HTTP layer for meetings: read the request, call the service, shape the answer."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.db.session import get_session
from showpath_api.livekit import LiveKitError, LiveKitGateway, get_livekit_gateway
from showpath_api.logging import get_logger
from showpath_api.schemas.meetings import MeetingCreate, MeetingCreated, MeetingOut
from showpath_api.services import meetings as meetings_service
from showpath_api.services.invites import InviteInvalidError, InviteNotOpenError
from showpath_api.services.progress import UnknownRoleError

router = APIRouter(prefix="/meetings", tags=["meetings"])
log = get_logger()

Session = Annotated[AsyncSession, Depends(get_session)]
Gateway = Annotated[LiveKitGateway, Depends(get_livekit_gateway)]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_meeting(body: MeetingCreate, session: Session, gateway: Gateway) -> MeetingCreated:
    """Join with an invite: returns what the browser needs to enter the video room."""
    try:
        return await meetings_service.create_meeting(session, gateway, body)
    except InviteInvalidError:
        # Same answer for unknown, expired and malformed codes: we give no hints.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invite not found or expired") from None
    except meetings_service.MissingChoiceError as error:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"{error.field} is required"
        ) from None
    except InviteNotOpenError as error:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"This meeting link opens at {error.opens_at.isoformat()}.",
        ) from None
    except UnknownRoleError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown role") from None
    except LiveKitError:
        log.error("livekit_failed", exc_info=True)
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "Could not start the meeting. Please try again."
        ) from None


@router.get("/{meeting_id}")
async def read_meeting(meeting_id: uuid.UUID, session: Session) -> MeetingOut:
    try:
        return await meetings_service.get_meeting(session, meeting_id)
    except meetings_service.MeetingNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Meeting not found") from None
