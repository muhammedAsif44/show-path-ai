"""Shapes of the private /internal endpoints used by the AI agent."""

import uuid
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: uuid.UUID
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
    ]
    limit: Annotated[int, Field(ge=1, le=20)] = 5


class SearchResult(BaseModel):
    kind: str
    heading: str | None
    text: str
    score: float
    similarity: float | None
    source: dict[str, Any]


class SearchResponse(BaseModel):
    results: list[SearchResult]


class PageMatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: uuid.UUID
    url: Annotated[str, StringConstraints(max_length=2000)] | None = None
    headings: (
        Annotated[list[Annotated[str, StringConstraints(max_length=300)]], Field(max_length=50)]
        | None
    ) = None


class PageMatchResponse(BaseModel):
    match: dict[str, Any] | None
    score: float | None


class PageListResponse(BaseModel):
    pages: list[dict[str, Any]]


GuideEventKind = Literal[
    "workflow_started",
    "arrow_shown",
    "click",
    "wrong_click",
    "wrong_page",
    "step_skipped",
    "button_missing",
    "workflow_done",
    "practice_done",  # "Now you try" finished alone
    "hint",  # a practice hint was given (detail: the level)
]


class StepAlertRequest(BaseModel):
    """The agent could not follow a step (for example its button was renamed)."""

    model_config = ConfigDict(extra="forbid")

    product_id: uuid.UUID
    workflow: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    step_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class GuideEventRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: uuid.UUID
    meeting_id: uuid.UUID
    kind: GuideEventKind
    workflow: Annotated[str, StringConstraints(max_length=200)] | None = None
    step_id: Annotated[str, StringConstraints(max_length=200)] | None = None
    detail: Annotated[str, StringConstraints(max_length=500)] | None = None


class UsageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: uuid.UUID
    usage: Annotated[dict[str, Annotated[float, Field(ge=0)]], Field(max_length=20)]


class RatingRequest(BaseModel):
    """The customer rated the meeting just before leaving."""

    model_config = ConfigDict(extra="forbid")

    product_id: uuid.UUID
    stars: Annotated[int, Field(ge=1, le=5)]
    comment: Annotated[str, StringConstraints(max_length=500)] = ""


class CreatedResponse(BaseModel):
    id: uuid.UUID
