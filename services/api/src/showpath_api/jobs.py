"""Background jobs (ARQ + Redis). Start the worker with:  pnpm run dev:jobs

The API puts a job on the Redis queue and answers the browser at once; this worker picks the
job up and does the slow work (reading the file, making embeddings).
"""

import sys
import uuid
from functools import lru_cache
from typing import Any, Protocol

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings

from showpath_api.config import get_settings
from showpath_api.db.session import get_sessionmaker
from showpath_api.knowledge.embeddings import get_embedding_provider
from showpath_api.knowledge.ingest import ingest_document
from showpath_api.knowledge.storage import get_storage
from showpath_api.logging import configure_logging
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


async def _startup(ctx: dict[str, Any]) -> None:
    configure_logging(get_settings().log_level)


class WorkerSettings:
    functions = [ingest_document_job, build_drafts_job]
    on_startup = _startup
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    max_jobs = 2  # embeddings use the CPU; a few at a time is enough


class JobQueue(Protocol):
    async def enqueue_ingest(self, document_id: uuid.UUID, company_id: uuid.UUID) -> None: ...

    async def enqueue_build(self, meeting_id: uuid.UUID, company_id: uuid.UUID) -> None: ...


class ArqQueue:
    def __init__(self) -> None:
        self._pool: ArqRedis | None = None

    async def enqueue_build(self, meeting_id: uuid.UUID, company_id: uuid.UUID) -> None:
        if self._pool is None:
            self._pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
        await self._pool.enqueue_job("build_drafts_job", str(meeting_id), str(company_id))

    async def enqueue_ingest(self, document_id: uuid.UUID, company_id: uuid.UUID) -> None:
        if self._pool is None:
            self._pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
        await self._pool.enqueue_job("ingest_document_job", str(document_id), str(company_id))


@lru_cache
def get_job_queue() -> JobQueue:
    """FastAPI dependency (tests replace it with a fake)."""
    return ArqQueue()
