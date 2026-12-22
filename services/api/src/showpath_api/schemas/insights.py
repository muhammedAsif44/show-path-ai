"""What the Insights endpoints send to the admin panel."""

import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class DayCount(BaseModel):
    day: date
    meetings: int
    questions: int


class Overview(BaseModel):
    start: date
    end: date
    meetings: int
    finished_meetings: int
    avg_minutes: float | None
    tasks_finished: int
    practice_finished: int
    handoffs: int
    wrong_clicks: int
    rating_avg: float | None
    rating_count: int
    human_hours_per_onboarding: float
    hours_saved: float
    cost_total: float | None  # USD, None = prices not set
    cost_per_meeting: float | None
    days: list[DayCount]


class WeekCount(BaseModel):
    week: date  # the Monday of the week
    count: int


class QuestionTopic(BaseModel):
    id: uuid.UUID
    name: str
    count: int
    unanswered: int
    example: str
    weeks: list[WeekCount]


class TopQuestions(BaseModel):
    topics: list[QuestionTopic]
    last_refresh: datetime | None


class ConfusingPage(BaseModel):
    page_key: str
    title: str
    page_id: uuid.UUID | None
    questions: int
    wrong_clicks: int
    hints: int
    score: int


class KnowledgeGap(BaseModel):
    id: uuid.UUID
    name: str
    count: int
    examples: list[str]
    last_seen: datetime


class OutdatedStep(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    alert_id: uuid.UUID  # the newest alert of this step
    workflow_id: uuid.UUID
    workflow_name: str
    step_number: int | None
    step_text: str
    reason: str
    times: int
    last_seen: datetime
    page_id: uuid.UUID | None
    page_title: str | None
    has_screenshot: bool


class RoleProgress(BaseModel):
    role: str
    customers: int
    tasks: int
    done: int
    taught: int
    percent_done: int


class Refresh(BaseModel):
    queued: bool = True


class InsightSettings(BaseModel):
    human_onboarding_hours: float = Field(ge=0, le=1000)
