"""Meeting transcripts: save lines (blurred), and delete them after the company's retention days.

Only text is saved, never audio or screen pictures. A company with retention 0 saves nothing.
"""

import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from showpath_api.db.session import set_company
from showpath_api.models import Company, Meeting, TranscriptLine
from showpath_api.teach.grouping import redact

MAX_LINE = 2000


async def save_lines(
    session: AsyncSession, meeting: Meeting, lines: Sequence[tuple[str, str, str, datetime]]
) -> int:
    """lines = (speaker, speaker_name, text, spoken_at). Returns how many were saved."""
    company = await session.get(Company, meeting.company_id)
    if company is None or company.transcript_retention_days <= 0:
        return 0
    saved = 0
    for speaker, name, text, spoken_at in lines:
        clean = " ".join(redact(text).split())[:MAX_LINE]
        if not clean:
            continue
        session.add(
            TranscriptLine(
                company_id=meeting.company_id,
                meeting_id=meeting.id,
                speaker=speaker,
                speaker_name=name[:80],
                text=clean,
                spoken_at=spoken_at,
            )
        )
        saved += 1
    return saved


async def delete_old_transcripts(sessions: async_sessionmaker[AsyncSession], now: datetime) -> int:
    """Runs in the background worker. Returns how many lines were deleted."""
    async with sessions() as session:
        companies = (
            await session.execute(select(Company.id, Company.transcript_retention_days))
        ).all()
    deleted = 0
    for company_id, days in companies:
        async with sessions() as session:
            await set_company(session, company_id)
            query = delete(TranscriptLine).where(TranscriptLine.company_id == company_id)
            if days > 0:  # 0 = keep nothing (also removes lines saved before the change)
                query = query.where(TranscriptLine.spoken_at < now - timedelta(days=days))
            result = await session.execute(query)
            deleted += result.rowcount or 0  # type: ignore[attr-defined]
            await session.commit()
    return deleted


async def lines_for(session: AsyncSession, meeting_id: uuid.UUID) -> list[TranscriptLine]:
    rows = await session.scalars(
        select(TranscriptLine)
        .where(TranscriptLine.meeting_id == meeting_id)
        .order_by(TranscriptLine.spoken_at, TranscriptLine.created_at)
    )
    return list(rows)
