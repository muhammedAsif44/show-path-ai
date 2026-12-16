"""What goes in and out of the learning-plan endpoints (admin panel and agent)."""

import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from showpath_api.schemas.common import Role

RoleKey = Role
RoleName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
ItemState = Literal["todo", "taught", "done"]


class RoleBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: RoleKey
    name: RoleName


class RoleOut(BaseModel):
    id: uuid.UUID
    key: str
    name: str
    items: int  # how many tasks its plan has


class PlanItemOut(BaseModel):
    id: uuid.UUID
    workflow_id: uuid.UUID
    workflow_key: str
    title: str


class PlanBody(BaseModel):
    """The whole checklist, in order. Saving keeps the progress of tasks that stay."""

    model_config = ConfigDict(extra="forbid")

    workflow_ids: Annotated[list[uuid.UUID], Field(max_length=40)]


class DraftItem(BaseModel):
    workflow: str = Field(description="The key of one task from the list")
    why: str = Field(description="One short sentence: why this role needs it")


class PlanDraft(BaseModel):
    """What the AI suggests. Never saved by itself: the admin reviews it first."""

    items: list[DraftItem]


class DraftOut(BaseModel):
    workflow_ids: list[uuid.UUID]
    reasons: list[str]


# --- for the agent ---


class RoleOption(BaseModel):
    key: str
    name: str


class MeetingPlanItem(BaseModel):
    id: uuid.UUID
    workflow: str
    title: str
    state: ItemState


class MeetingPlan(BaseModel):
    role: str | None  # None: unknown, the AI asks the customer
    role_name: str | None
    roles: list[RoleOption]
    items: list[MeetingPlanItem]


class SetRoleBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: uuid.UUID
    role: RoleKey


class ProgressBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: uuid.UUID
    state: ItemState
