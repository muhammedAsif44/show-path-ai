"""Shared test setup.

- A separate database "showpath_test" is created on the same Postgres as development
  (your dev data is never touched). Tables come from the real Alembic migrations.
- Every test starts with empty tables.
- LiveKit is replaced by a fake: no network, no keys needed.
"""

import asyncio
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from showpath_api.config import Settings, get_settings
from showpath_api.db.session import get_session, make_engine
from showpath_api.jobs import get_job_queue
from showpath_api.knowledge.embeddings import FakeEmbeddingProvider, get_embedding_provider
from showpath_api.knowledge.storage import MemoryStorage, get_storage
from showpath_api.livekit import LiveKitError, LiveKitGateway, get_livekit_gateway
from showpath_api.mailer.provider import MemoryEmail, get_email_provider
from showpath_api.main import create_app

API_ROOT = Path(__file__).resolve().parents[1]
TEST_DB_NAME = "showpath_test"


class FakeLiveKit:
    """Records what the API asked LiveKit to do. Set `fail = True` to simulate an outage."""

    url = "wss://fake.livekit.example"

    def __init__(self) -> None:
        self.tokens: list[dict[str, str]] = []
        self.dispatches: list[dict[str, Any]] = []
        self.fail = False

    def create_join_token(self, *, identity: str, name: str, room_name: str) -> str:
        self.tokens.append({"identity": identity, "name": name, "room_name": room_name})
        return f"fake-token-for-{room_name}"

    def create_staff_token(self, *, identity: str, name: str, room_name: str) -> str:
        self.tokens.append({"identity": identity, "name": name, "room_name": room_name})
        return f"fake-staff-token-for-{room_name}"

    async def dispatch_agent(self, *, room_name: str, metadata: dict[str, Any]) -> None:
        if self.fail:
            raise LiveKitError("fake outage")
        self.dispatches.append({"room_name": room_name, "metadata": metadata})


def test_database_url() -> str:
    """Same server as development, but the database name is showpath_test."""
    url = make_url(get_settings().database_url).set(database=TEST_DB_NAME)
    return url.render_as_string(hide_password=False)


async def _create_test_database() -> None:
    admin_url = make_url(get_settings().database_url).set(database="postgres")
    engine = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
    try:
        async with engine.connect() as conn:
            exists = await conn.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": TEST_DB_NAME}
            )
            if not exists:
                await conn.execute(text(f'CREATE DATABASE "{TEST_DB_NAME}"'))
    finally:
        await engine.dispose()


def _migrate(url: str) -> None:
    config = Config(str(API_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(API_ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(config, "head")


@pytest.fixture(scope="session")
async def engine() -> AsyncIterator[AsyncEngine]:
    await _create_test_database()
    url = test_database_url()
    # Alembic runs its own event loop, so run it in a worker thread.
    await asyncio.to_thread(_migrate, url)
    # Same as the app: connections run as the non-superuser role, so Row-Level Security applies.
    test_engine = make_engine(url)
    yield test_engine
    await test_engine.dispose()


@pytest.fixture(scope="session")
async def owner_engine(engine: AsyncEngine) -> AsyncIterator[AsyncEngine]:
    """The database owner (superuser). Only for cleaning tables between tests."""
    owner = create_async_engine(test_database_url())
    yield owner
    await owner.dispose()


@pytest.fixture
async def clean_tables(owner_engine: AsyncEngine) -> None:
    async with owner_engine.begin() as conn:
        await conn.execute(
            text(
                "TRUNCATE chunks, workflow_steps, workflows, page_cards, documents, "
                "meetings, invites, products, companies, users RESTART IDENTITY CASCADE"
            )
        )


@pytest.fixture
async def session(engine: AsyncEngine, clean_tables: None) -> AsyncIterator[AsyncSession]:
    async with async_sessionmaker(engine, expire_on_commit=False)() as s:
        yield s


@pytest.fixture
def livekit() -> FakeLiveKit:
    return FakeLiveKit()


ADMIN_KEY = "test-admin-key-123"
INTERNAL_TOKEN = "test-internal-token-456"


class FakeQueue:
    """Records jobs instead of sending them to Redis."""

    def __init__(self) -> None:
        self.jobs: list[tuple[uuid.UUID, uuid.UUID]] = []
        self.builds: list[tuple[uuid.UUID, uuid.UUID]] = []
        self.recaps: list[tuple[uuid.UUID, uuid.UUID]] = []
        self.handoffs: list[tuple[uuid.UUID, uuid.UUID]] = []
        self.insights: list[tuple[uuid.UUID, uuid.UUID]] = []

    async def enqueue_insights(self, product_id: uuid.UUID, company_id: uuid.UUID) -> None:
        self.insights.append((product_id, company_id))

    async def enqueue_handoff(self, handoff_id: uuid.UUID, company_id: uuid.UUID) -> None:
        self.handoffs.append((handoff_id, company_id))

    async def enqueue_recap(self, meeting_id: uuid.UUID, company_id: uuid.UUID) -> None:
        self.recaps.append((meeting_id, company_id))

    async def enqueue_build(self, meeting_id: uuid.UUID, company_id: uuid.UUID) -> None:
        self.builds.append((meeting_id, company_id))

    async def enqueue_ingest(self, document_id: uuid.UUID, company_id: uuid.UUID) -> None:
        self.jobs.append((document_id, company_id))


@pytest.fixture
def storage() -> MemoryStorage:
    return MemoryStorage()


@pytest.fixture
def queue() -> FakeQueue:
    return FakeQueue()


@pytest.fixture
def mailbox() -> MemoryEmail:
    return MemoryEmail()


@pytest.fixture
def embedder() -> FakeEmbeddingProvider:
    return FakeEmbeddingProvider()


@pytest.fixture
def sessions(engine: AsyncEngine, clean_tables: None) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
def app(
    engine: AsyncEngine,
    clean_tables: None,
    livekit: FakeLiveKit,
    storage: MemoryStorage,
    queue: FakeQueue,
    embedder: FakeEmbeddingProvider,
    mailbox: MemoryEmail,
) -> FastAPI:
    """The real app, with the database pointed at showpath_test and LiveKit faked."""
    application = create_app()
    maker = async_sessionmaker(engine, expire_on_commit=False)

    async def override_session() -> AsyncIterator[AsyncSession]:
        async with maker() as s:
            yield s

    def override_gateway() -> LiveKitGateway:
        return livekit

    def override_settings() -> Settings:
        return Settings(
            admin_key=SecretStr(ADMIN_KEY),
            internal_token=SecretStr(INTERNAL_TOKEN),
            meet_base_url="https://meet.test",
            upload_max_mb=1,
        )

    application.dependency_overrides[get_session] = override_session
    application.dependency_overrides[get_livekit_gateway] = override_gateway
    application.dependency_overrides[get_settings] = override_settings
    application.dependency_overrides[get_storage] = lambda: storage
    application.dependency_overrides[get_job_queue] = lambda: queue
    application.dependency_overrides[get_embedding_provider] = lambda: embedder
    application.dependency_overrides[get_email_provider] = lambda: mailbox
    return application


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
