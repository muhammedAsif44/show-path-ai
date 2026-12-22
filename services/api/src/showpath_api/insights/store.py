"""Save the questions of a finished meeting for Insights (blurred; no names, no emails)."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.models import InsightQuestion, Meeting
from showpath_api.teach.grouping import redact

MAX_QUESTIONS = 50


@dataclass(frozen=True)
class AskedQuestion:
    question: str
    page_key: str | None
    answered: bool


async def save_questions(
    session: AsyncSession, meeting: Meeting, asked: Sequence[AskedQuestion]
) -> int:
    """Replace the meeting's questions (the end call may arrive twice). Returns how many."""
    await session.execute(delete(InsightQuestion).where(InsightQuestion.meeting_id == meeting.id))
    count = 0
    for item in asked[:MAX_QUESTIONS]:
        text = " ".join(redact(item.question).split())[:500]
        if not text:
            continue
        session.add(
            InsightQuestion(
                id=uuid.uuid4(),
                company_id=meeting.company_id,
                product_id=meeting.product_id,
                meeting_id=meeting.id,
                question=text,
                page_key=(item.page_key or None) and item.page_key[:200],
                answered=item.answered,
            )
        )
        count += 1
    return count
