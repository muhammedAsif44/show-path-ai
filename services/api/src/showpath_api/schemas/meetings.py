"""What goes in and out of the meetings endpoints (Pydantic checks every field)."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, StringConstraints

Language = Literal["en", "ml", "hi"]
MeetingStatus = Literal["created", "live", "ended"]


class MeetingCreate(BaseModel):
    """Body of POST /meetings."""

    model_config = ConfigDict(extra="forbid")

    product_slug: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    customer_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
    ]
    customer_email: EmailStr
    language: Language


class MeetingCreated(BaseModel):
    """Answer of POST /meetings. The token is the customer's pass for the video room."""

    meeting_id: uuid.UUID
    livekit_url: str
    token: str


class MeetingOut(BaseModel):
    """Answer of GET /meetings/{id}. No name or email: this endpoint has no login yet."""

    id: uuid.UUID
    status: MeetingStatus
    product_slug: str
    language: Language
    room_name: str
    created_at: datetime
    ended_at: datetime | None
