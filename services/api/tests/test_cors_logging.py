import json
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from showpath_api.config import Settings
from showpath_api.main import app


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def test_health_ok(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


async def test_cors_allows_meet_origin(client: AsyncClient) -> None:
    response = await client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


async def test_cors_blocks_other_origin(client: AsyncClient) -> None:
    response = await client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers


async def test_request_id_is_returned_and_reused(client: AsyncClient) -> None:
    made_up = await client.get("/health")
    assert len(made_up.headers["x-request-id"]) >= 16
    echoed = await client.get("/health", headers={"X-Request-ID": "abc123"})
    assert echoed.headers["x-request-id"] == "abc123"


async def test_logs_are_json_with_request_id(
    client: AsyncClient, capsys: pytest.CaptureFixture[str]
) -> None:
    await client.get("/health", headers={"X-Request-ID": "log-test-1"})
    lines = [ln for ln in capsys.readouterr().out.splitlines() if ln.startswith("{")]
    records = [json.loads(ln) for ln in lines]
    started = [r for r in records if r.get("event") == "request_started"]
    assert started
    assert started[-1]["request_id"] == "log-test-1"


def test_cors_origins_can_be_a_comma_separated_string() -> None:
    settings = Settings(cors_origins="http://a.test, http://b.test")
    assert settings.cors_origins == ["http://a.test", "http://b.test"]


def test_secrets_are_hidden_in_repr() -> None:
    settings = Settings(livekit_api_secret="super-secret-value")
    assert "super-secret-value" not in repr(settings)
