"""Async database connection.

An "engine" holds the connection pool. A "session" is one unit of work (one request):
you add rows, then commit (save) or roll back (undo).

Safety: every connection switches to the role `showpath_app` (not a superuser), because Postgres
skips Row-Level Security for superusers. Migrations run separately as the owner.
"""

import uuid
from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Any

from pgvector.asyncpg import register_vector
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from showpath_api.config import get_settings

APP_ROLE = "showpath_app"


def make_engine(url: str) -> AsyncEngine:
    """An engine whose connections run as the app role and understand pgvector values."""
    engine = create_async_engine(url, pool_pre_ping=True)

    @event.listens_for(engine.sync_engine, "connect")
    def on_connect(dbapi_connection: Any, _record: Any) -> None:
        async def setup(conn: Any) -> None:
            await conn.execute(f"SET ROLE {APP_ROLE}")
            await register_vector(conn)

        dbapi_connection.run_async(setup)

    return engine


@lru_cache
def get_engine() -> AsyncEngine:
    return make_engine(get_settings().database_url)


@lru_cache
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: gives each request its own session."""
    async with get_sessionmaker()() as session:
        yield session


async def set_company(session: AsyncSession, company_id: uuid.UUID) -> None:
    """Tell Postgres which company this transaction works for (Row-Level Security reads it).

    Lasts until commit or rollback, so call it again at the start of every transaction.
    """
    await session.execute(
        text("SELECT set_config('app.company_id', :company_id, true)"),
        {"company_id": str(company_id)},
    )
