"""What goes in and out of the invite endpoints."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from showpath_api.schemas.common import Language, Role
from showpath_api.schemas.meetings import Name
from showpath_api.schemas.plans import RoleOption


class InviteCreate(BaseModel):
    """Body of POST /invites (staff only)."""

    model_config = ConfigDict(extra="forbid")

    product_slug: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    customer_name: Name
    customer_email: EmailStr
    role: Role | None = None
    language: Language | None = None
    expires_in_days: Annotated[int, Field(ge=1, le=90)] | None = None


class InviteCreated(BaseModel):
    """The code and link are shown ONCE. We only keep a hash, so we cannot show them again."""

    invite_id: uuid.UUID
    code: str
    join_url: str
    expires_at: datetime


class InviteLookup(BaseModel):
    """Body of POST /invites/lookup. The code is in the body, so it stays out of logs."""

    model_config = ConfigDict(extra="forbid")

    code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=20)]


class InviteInfo(BaseModel):
    """What the join page needs to prefill the form. No email."""

    product_name: str
    product_slug: str
    customer_name: str
    role: Role | None
    language: Language | None
    needs_role: bool
    roles: list[RoleOption] = []  # the product's roles, for the join form
    mode: Literal["customer", "teach"] = "customer"
    presenter_name: str = "Maya"
    expires_at: datetime
    opens_at: datetime | None = None  # booked meeting: the link works only from this time
