"""Shapes of the private /internal endpoints used by the AI agent."""

import uuid
from typing import Annotated, Any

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
