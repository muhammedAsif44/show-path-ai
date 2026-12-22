"""What goes in and out of the booking and recap endpoints."""

import re
import uuid
from datetime import datetime
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator

from showpath_api.schemas.meetings import Name

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class AvailabilityBody(BaseModel):
    """Weekly hours, e.g. {"mon": [["10:00", "13:00"], ["14:00", "17:00"]]}."""

    model_config = ConfigDict(extra="forbid")

    timezone: str = "Asia/Kolkata"
    slot_minutes: Annotated[int, Field(ge=15, le=180)] = 30
    weekly: dict[str, list[tuple[str, str]]] = {}

    @field_validator("timezone")
    @classmethod
    def real_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("unknown time zone, e.g. Asia/Kolkata") from None
        return value

    @field_validator("weekly")
    @classmethod
    def good_hours(
        cls, value: dict[str, list[tuple[str, str]]]
    ) -> dict[str, list[tuple[str, str]]]:
        for day, ranges in value.items():
            if day not in DAYS:
                raise ValueError(f"day must be one of {', '.join(DAYS)}")
            for start, end in ranges:
                if not (_HHMM.match(start) and _HHMM.match(end)) or start >= end:
                    raise ValueError(f"{day}: use HH:MM, start before end")
        return value


class AvailabilityView(AvailabilityBody):
    """What the admin sees: the hours, plus the public booking page address."""

    book_url: str


class BookingRow(BaseModel):
    id: uuid.UUID
    name: str
    email: str
    starts_at: datetime
    status: str


class BookingPage(BaseModel):
    product_name: str
    timezone: str
    slot_minutes: int
    slots: list[datetime]  # UTC start times


class BookingStart(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    email: EmailStr
    starts_at: datetime


class BookingStarted(BaseModel):
    booking_id: uuid.UUID


class BookingVerify(BaseModel):
    model_config = ConfigDict(extra="forbid")

    booking_id: uuid.UUID
    code: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\d{6}$")]


class BookingDone(BaseModel):
    starts_at: datetime
    ends_at: datetime
    join_url: str


class QuestionAnswer(BaseModel):
    question: Annotated[str, StringConstraints(max_length=500)]
    answer: Annotated[str, StringConstraints(max_length=1000)]
    # For Insights: the page the customer was on (our page card key) and whether the AI knew.
    page: Annotated[str, StringConstraints(max_length=200)] | None = None
    answered: bool = True


class MeetingEndBody(BaseModel):
    """Sent by the agent when the meeting is over."""

    model_config = ConfigDict(extra="forbid")

    product_id: uuid.UUID
    questions: Annotated[list[QuestionAnswer], Field(max_length=20)] = []
