"""What goes in and out of the admin panel endpoints."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from showpath_api.schemas.common import Language, Role

StaffRole = Literal["owner", "admin", "editor", "support"]

Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Long = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
Password = Annotated[str, StringConstraints(min_length=10, max_length=200)]
Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{1,59}$")]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoginBody(Body):
    email: EmailStr
    password: Annotated[str, StringConstraints(min_length=1, max_length=200)]


class GoogleBody(Body):
    credential: Annotated[str, StringConstraints(min_length=20, max_length=5000)]


class AcceptInviteBody(Body):
    code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=20, max_length=200)]
    name: Short
    password: Password


class MeOut(BaseModel):
    email: str
    name: str
    role: StaffRole
    company_name: str


class AuthConfig(BaseModel):
    google_client_id: str


class TeamInviteBody(Body):
    email: EmailStr
    role: StaffRole


class TeamInviteOut(BaseModel):
    link: str  # shown once
    expires_at: datetime


class MemberOut(BaseModel):
    user_id: uuid.UUID
    email: str
    name: str
    role: StaffRole


class RoleBody(Body):
    role: StaffRole


class ProductBody(Body):
    name: Short
    slug: Slug
    domains: Annotated[list[Short], Field(max_length=20)] = []


class ProductOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    domains: list[str]
    has_logo: bool
    is_live: bool


class Box(Body):
    """Where a button is on the screenshot, as fractions 0..1 of its width and height."""

    x: Annotated[float, Field(ge=0, le=1)]
    y: Annotated[float, Field(ge=0, le=1)]
    w: Annotated[float, Field(gt=0, le=1)]
    h: Annotated[float, Field(gt=0, le=1)]


class ElementBody(Body):
    name: Short
    role: Short
    purpose: Long = ""
    box: Box | None = None


class PageBody(Body):
    title: Short
    url_pattern: Short
    headings: Annotated[list[Short], Field(max_length=30)] = []
    description: Long = ""
    menu_path: Annotated[list[Short], Field(max_length=5)] = []
    elements: Annotated[list[ElementBody], Field(max_length=100)] = []


class PageOut(PageBody):
    id: uuid.UUID
    key: str
    has_screenshot: bool


class Target(Body):
    text: Short
    role: Short


class Narration(Body):
    en: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    ml: Long = ""
    hi: Long = ""


class StepBody(Body):
    page_id: uuid.UUID
    target: Target
    narration: Narration
    optional: bool = False


class WorkflowBody(Body):
    name: Short
    description: Long = ""
    example_questions: Annotated[list[Short], Field(max_length=30)] = []
    steps: Annotated[list[StepBody], Field(min_length=1, max_length=50)]


class WorkflowOut(BaseModel):
    id: uuid.UUID
    key: str
    name: str
    description: str
    example_questions: list[str]
    steps: list[StepBody]  # may be empty if the pages were deleted


class PresenterBody(Body):
    name: Short = "Maya"
    avatar: Literal["none", "simli", "anam"] = "none"
    avatar_id: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""
    voice: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] = ""
    languages: Annotated[list[Language], Field(min_length=1, max_length=3)] = ["en"]
    greeting: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""
    tone: Literal["friendly", "formal"] = "friendly"
    arrow_color: Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")] = "#FF6B4A"
    booking_url: Annotated[str, StringConstraints(pattern=r"^($|https?://[^\s\"'<>]{1,500}$)")] = ""


class CustomerInviteBody(Body):
    customer_name: Short
    customer_email: EmailStr
    role: Role | None = None
    language: Language | None = None


class MeetingRow(BaseModel):
    id: uuid.UUID
    customer_name: str
    role: str | None
    language: str
    status: str
    created_at: datetime
    usage: dict[str, float] | None = None
