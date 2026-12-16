"""Test questions, test runs and the go-live switch."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class QuestionBody(Body):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]
    workflow: Text | None = None
    facts: Annotated[list[Text], Field(max_length=10)] = []
    not_sure: bool = False

    @model_validator(mode="after")
    def one_expectation(self) -> "QuestionBody":
        if sum([self.workflow is not None, bool(self.facts), self.not_sure]) != 1:
            raise ValueError("Choose exactly one: a task, expected words, or 'not sure'")
        return self


class QuestionOut(BaseModel):
    id: uuid.UUID
    question: str
    workflow: str | None
    facts: list[str]
    not_sure: bool


class ScoreOut(BaseModel):
    name: str
    passed: int
    total: int
    minimum: float
    ok: bool


class RunOut(BaseModel):
    id: uuid.UUID
    status: Literal["queued", "running", "done", "failed"]
    passed: bool
    scores: list[ScoreOut]
    failures: list[str]
    error: str
    created_at: datetime


class LiveBody(Body):
    live: bool


class ClaimedRun(BaseModel):
    """What the test worker needs to run one test."""

    run_id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    questions: list[QuestionOut]


class RunResult(Body):
    product_id: uuid.UUID
    status: Literal["done", "failed"]
    passed: bool = False
    scores: list[ScoreOut] = []
    failures: Annotated[list[str], Field(max_length=200)] = []
    error: Annotated[str, StringConstraints(max_length=500)] = ""
