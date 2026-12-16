"""Teach mode: recorded events, drafts, and what the AI is asked to write."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from showpath_api.schemas.admin import ElementBody, Long, Narration, Short, Target


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TeachEventBody(Body):
    """Sent by the agent during a teach session."""

    product_id: uuid.UUID
    meeting_id: uuid.UUID
    kind: Literal["snapshot", "click", "speech"]
    data: dict[str, Any]
    screenshot_b64: Annotated[str, StringConstraints(max_length=7_000_000)] | None = None


class TeachFinishBody(Body):
    product_id: uuid.UUID
    meeting_id: uuid.UUID


class TeachStarted(BaseModel):
    join_url: str  # shown once


class TeachSession(BaseModel):
    meeting_id: uuid.UUID
    expert: str
    created_at: datetime
    build_status: str
    build_error: str
    events: int


# ---- drafts ---------------------------------------------------------------------------------


class DraftPage(Body):
    title: Short
    url_pattern: Short
    headings: Annotated[list[Short], Field(max_length=30)] = []
    description: Long = ""
    elements: Annotated[list[ElementBody], Field(max_length=100)] = []


class DraftStep(Body):
    page_url: Short  # which page: its URL pattern
    target: Target
    narration: Narration
    optional: bool = False


class DraftWorkflow(Body):
    name: Short
    description: Long = ""
    example_questions: Annotated[list[Short], Field(max_length=30)] = []
    steps: Annotated[list[DraftStep], Field(min_length=1, max_length=50)]


class DraftOut(BaseModel):
    id: uuid.UUID
    kind: Literal["page", "workflow"]
    status: Literal["draft", "accepted", "published"]
    data: dict[str, Any]
    note: str
    has_screenshot: bool


class DraftUpdate(Body):
    status: Literal["draft", "accepted"] = "accepted"
    data: dict[str, Any]


class PublishResult(BaseModel):
    pages: int
    workflows: int
    skipped: list[str]


# ---- what the AI writes (it may only point at things by number) -------------------------------


class WrittenElement(BaseModel):
    element: int
    purpose: str


class WrittenPage(BaseModel):
    page: int
    title: str
    description: str
    elements: list[WrittenElement]


class WrittenStep(BaseModel):
    click: int
    narration: str


class WrittenWorkflow(BaseModel):
    name: str
    description: str
    example_questions: list[str]
    steps: list[WrittenStep]


class Written(BaseModel):
    pages: list[WrittenPage]
    workflows: list[WrittenWorkflow]
