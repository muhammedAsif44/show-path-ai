"""Background jobs (ARQ + Redis). Start the worker with:  pnpm run dev:jobs

The API puts a job on the Redis queue and answers the browser at once; this worker picks the
job up and does the slow work (reading the file, making embeddings).
"""

import sys
import uuid
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any, Protocol

from arq import create_pool, cron
from arq.connections import ArqRedis, RedisSettings

from showpath_api.config import get_settings
from showpath_api.db.session import get_sessionmaker
from showpath_api.handoff.alert import send_handoff_alert
from showpath_api.handoff.channels import build_channels
from showpath_api.insights.refresh import refresh_one, run_daily
from showpath_api.insights.weekly import send_weekly
from showpath_api.knowledge.embeddings import get_embedding_provider
from showpath_api.knowledge.ingest import ingest_document
from showpath_api.knowledge.storage import get_storage
from showpath_api.logging import configure_logging
from showpath_api.mailer.provider import get_email_provider
from showpath_api.recap.build import send_recap
from showpath_api.services.booking import send_due_reminders
from showpath_api.services.transcripts import delete_old_transcripts
from showpath_api.teach.builder import build_drafts
from showpath_api.teach.llm import get_drafter

# ARQ's log lines contain characters (like an arrow) that the Windows console cannot print.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")


async def ingest_document_job(ctx: dict[str, Any], document_id: str, company_id: str) -> str:
    return await ingest_document(
        get_sessionmaker(),
        get_storage(),
        get_embedding_provider(),
        uuid.UUID(document_id),
        uuid.UUID(company_id),
    )


async def build_drafts_job(ctx: dict[str, Any], meeting_id: str, company_id: str) -> str:
    return await build_drafts(
        get_sessionmaker(), get_drafter, uuid.UUID(meeting_id), uuid.UUID(company_id)
    )


async def send_recap_job(ctx: dict[str, Any], meeting_id: str, company_id: str) -> str:
    return await send_recap(
        get_sessionmaker(),
        get_storage(),
        get_email_provider(),
        uuid.UUID(meeting_id),
        uuid.UUID(company_id),
    )


async def reminders_job(ctx: dict[str, Any]) -> int:
    """Runs every minute (cron): sends booking reminders that are due."""
    return await send_due_reminders(get_sessionmaker(), get_email_provider(), datetime.now(UTC))


async def handoff_alert_job(ctx: dict[str, Any], handoff_id: str, company_id: str) -> str:
    """Tell the team a customer needs a person (AI summary + email/Slack)."""
    return await send_handoff_alert(
        get_sessionmaker(),
        get_storage(),
        build_channels(get_settings(), get_email_provider()),
        get_drafter,
        uuid.UUID(handoff_id),
        uuid.UUID(company_id),
    )


async def transcripts_cleanup_job(ctx: dict[str, Any]) -> int:
    """Runs every hour (cron): deletes transcripts older than each company's retention days."""
    return await delete_old_transcripts(get_sessionmaker(), datetime.now(UTC))


async def insights_job(ctx: dict[str, Any]) -> int:
    """Runs every night (cron): groups the customers' questions and names the groups."""
    settings = get_settings()
    if not settings.insights_enabled:
        return 0
    return await run_daily(
        get_sessionmaker(), get_embedding_provider(), get_drafter, settings, datetime.now(UTC)
    )


async def refresh_insights_job(ctx: dict[str, Any], product_id: str, company_id: str) -> int:
    """ "Refresh now" in the admin panel: one product."""
    return await refresh_one(
        get_sessionmaker(),
        uuid.UUID(company_id),
        uuid.UUID(product_id),
        get_embedding_provider(),
        get_drafter,
        get_settings(),
        datetime.now(UTC),
    )


async def weekly_summary_job(ctx: dict[str, Any]) -> int:
    """Runs once a week (cron): the Insights summary email for company admins."""
    settings = get_settings()
    if not settings.insights_enabled:
        return 0
    return await send_weekly(get_sessionmaker(), get_email_provider(), settings, datetime.now(UTC))


async def _startup(ctx: dict[str, Any]) -> None:
    configure_logging(get_settings().log_level)


class WorkerSettings:
    functions = [
        ingest_document_job,
        build_drafts_job,
        send_recap_job,
        handoff_alert_job,
        refresh_insights_job,
    ]
    # A cron job is a timer: ARQ runs it at these seconds of every minute (here: second 0).
    cron_jobs = [
        cron(reminders_job, second=0, run_at_startup=True),
        cron(transcripts_cleanup_job, minute=5, second=30, run_at_startup=True),
        cron(insights_job, hour=get_settings().insights_hour_utc, minute=30, second=0),
        cron(
            weekly_summary_job,
            weekday=get_settings().insights_weekly_weekday,
            hour=get_settings().insights_weekly_hour_utc,
            minute=30,
            second=0,
        ),
    ]
    on_startup = _startup
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    max_jobs = 2  # embeddings use the CPU; a few at a time is enough


class JobQueue(Protocol):
    async def enqueue_ingest(self, document_id: uuid.UUID, company_id: uuid.UUID) -> None: ...

    async def enqueue_build(self, meeting_id: uuid.UUID, company_id: uuid.UUID) -> None: ...

    async def enqueue_recap(self, meeting_id: uuid.UUID, company_id: uuid.UUID) -> None: ...

    async def enqueue_handoff(self, handoff_id: uuid.UUID, company_id: uuid.UUID) -> None: ...

    async def enqueue_insights(self, product_id: uuid.UUID, company_id: uuid.UUID) -> None: ...


class ArqQueue:
    def __init__(self) -> None:
        self._pool: ArqRedis | None = None

    async def enqueue_build(self, meeting_id: uuid.UUID, company_id: uuid.UUID) -> None:
        if self._pool is None:
            self._pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
        await self._pool.enqueue_job("build_drafts_job", str(meeting_id), str(company_id))

    async def enqueue_recap(self, meeting_id: uuid.UUID, company_id: uuid.UUID) -> None:
        if self._pool is None:
            self._pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
        # The job id makes a second "meeting ended" for the same meeting a no-op.
        await self._pool.enqueue_job(
            "send_recap_job", str(meeting_id), str(company_id), _job_id=f"recap-{meeting_id}"
        )

    async def enqueue_handoff(self, handoff_id: uuid.UUID, company_id: uuid.UUID) -> None:
        if self._pool is None:
            self._pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
        await self._pool.enqueue_job(
            "handoff_alert_job", str(handoff_id), str(company_id), _job_id=f"handoff-{handoff_id}"
        )

    async def enqueue_insights(self, product_id: uuid.UUID, company_id: uuid.UUID) -> None:
        if self._pool is None:
            self._pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
        await self._pool.enqueue_job(
            "refresh_insights_job",
            str(product_id),
            str(company_id),
            _job_id=f"insights-{product_id}",
        )

    async def enqueue_ingest(self, document_id: uuid.UUID, company_id: uuid.UUID) -> None:
        if self._pool is None:
            self._pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
        await self._pool.enqueue_job("ingest_document_job", str(document_id), str(company_id))


@lru_cache
def get_job_queue() -> JobQueue:
    """FastAPI dependency (tests replace it with a fake)."""
    return ArqQueue()
