"""What goes in and out of the meetings endpoints (Pydantic checks every field)."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

from showpath_api.schemas.common import Language, MeetingStatus, Role

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class MeetingCreate(BaseModel):
    """Body of POST /meetings: the customer confirms the join form.

    The email is NOT here. It comes from the invite, so nobody can join as someone else.
    Leave a field out to use the invite's preset. `role` and `language` are required if the
    invite does not preset them.
    """

    model_config = ConfigDict(extra="forbid")

    invite_code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=20)]
    customer_name: Name | None = None
    language: Language | None = None
    role: Role | None = None


class MeetingCreated(BaseModel):
    """Answer of POST /meetings. The token is the customer's pass for the video room."""

    meeting_id: uuid.UUID
    livekit_url: str
    token: str
    mode: Literal["customer", "teach"] = "customer"  # teach = the session is recorded
    presenter_name: str = "Maya"


class MeetingOut(BaseModel):
    """Answer of GET /meetings/{id}. No name or email: this endpoint has no login yet."""

    id: uuid.UUID
    status: MeetingStatus
    product_slug: str
    language: Language
    role: Role | None
    room_name: str
    created_at: datetime
    ended_at: datetime | None
