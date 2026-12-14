import hashlib
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.config import Settings, get_settings
from showpath_api.models import Invite
from tests.conftest import ADMIN_KEY
from tests.helpers import make_invite, make_product

NEW_INVITE = {
    "product_slug": "orvynpms",
    "customer_name": "Ravi Kumar",
    "customer_email": "ravi@example.com",
}
ADMIN = {"X-Admin-Key": ADMIN_KEY}


async def test_staff_can_create_an_invite(client: AsyncClient, session: AsyncSession) -> None:
    await make_product(session)
    response = await client.post(
        "/invites", json={**NEW_INVITE, "role": "accountant", "language": "en"}, headers=ADMIN
    )
    assert response.status_code == 201
    body = response.json()
    assert len(body["code"]) >= 40
    assert body["join_url"] == f"https://meet.test/join/{body['code']}"
    expires = datetime.fromisoformat(body["expires_at"])
    assert timedelta(days=6, hours=23) < expires - datetime.now(UTC) < timedelta(days=7, hours=1)


async def test_expiry_can_be_set(client: AsyncClient, session: AsyncSession) -> None:
    await make_product(session)
    response = await client.post(
        "/invites", json={**NEW_INVITE, "expires_in_days": 2}, headers=ADMIN
    )
    expires = datetime.fromisoformat(response.json()["expires_at"])
    assert timedelta(days=1, hours=23) < expires - datetime.now(UTC) < timedelta(days=2, hours=1)


async def test_creating_invites_needs_the_admin_key(
    client: AsyncClient, session: AsyncSession
) -> None:
    await make_product(session)
    assert (await client.post("/invites", json=NEW_INVITE)).status_code == 401
    wrong = await client.post("/invites", json=NEW_INVITE, headers={"X-Admin-Key": "nope"})
    assert wrong.status_code == 401
    assert (await session.scalar(select(Invite))) is None


async def test_endpoint_is_off_when_no_admin_key_is_configured(
    app: FastAPI, client: AsyncClient, session: AsyncSession
) -> None:
    await make_product(session)
    app.dependency_overrides[get_settings] = lambda: Settings(admin_key=SecretStr(""))
    for headers in ({}, {"X-Admin-Key": ""}, {"X-Admin-Key": "anything"}):
        response = await client.post("/invites", json=NEW_INVITE, headers=headers)
        assert response.status_code == 401


async def test_invite_for_unknown_product_is_404(client: AsyncClient) -> None:
    response = await client.post("/invites", json=NEW_INVITE, headers=ADMIN)
    assert response.status_code == 404


@pytest.mark.parametrize(
    "change",
    [
        {"customer_email": "not-an-email"},
        {"customer_name": " "},
        {"role": "wizard"},
        {"language": "fr"},
        {"expires_in_days": 0},
        {"expires_in_days": 91},
        {"unknown_field": 1},
    ],
)
async def test_invite_bad_input_is_422(
    client: AsyncClient, session: AsyncSession, change: dict[str, object]
) -> None:
    await make_product(session)
    response = await client.post("/invites", json={**NEW_INVITE, **change}, headers=ADMIN)
    assert response.status_code == 422


async def test_only_a_hash_of_the_code_is_stored(
    client: AsyncClient, session: AsyncSession
) -> None:
    await make_product(session)
    created = (await client.post("/invites", json=NEW_INVITE, headers=ADMIN)).json()
    invite = await session.scalar(select(Invite))
    assert invite is not None
    assert invite.code_hash == hashlib.sha256(created["code"].encode()).hexdigest()
    row = {c.name: str(getattr(invite, c.name)) for c in Invite.__table__.columns}
    assert all(created["code"] not in value for value in row.values())


async def test_two_invites_get_different_codes(session: AsyncSession) -> None:
    await make_product(session)
    first = await make_invite(session)
    second = await make_invite(session)
    assert first.code != second.code


async def test_lookup_returns_prefill_data_without_the_email(
    client: AsyncClient, session: AsyncSession
) -> None:
    await make_product(session)
    preset = await make_invite(session, role="accountant", language="ml")
    response = await client.post("/invites/lookup", json={"code": preset.code})
    assert response.status_code == 200
    body = response.json()
    assert body["product_name"] == "Orvyn PMS"
    assert body["product_slug"] == "orvynpms"
    assert body["customer_name"] == "Ravi Kumar"
    assert (body["role"], body["language"], body["needs_role"]) == ("accountant", "ml", False)
    assert "email" not in response.text.lower()

    open_invite = await make_invite(session, role=None, language=None)
    body = (await client.post("/invites/lookup", json={"code": open_invite.code})).json()
    assert (body["role"], body["language"], body["needs_role"]) == (None, None, True)


async def test_lookup_of_a_bad_code_is_404(client: AsyncClient, session: AsyncSession) -> None:
    await make_product(session)
    response = await client.post("/invites/lookup", json={"code": "z" * 43})
    assert response.status_code == 404
    assert (await client.post("/invites/lookup", json={"code": "short"})).status_code == 422


async def test_the_code_never_appears_in_logs(
    client: AsyncClient, session: AsyncSession, capsys: pytest.CaptureFixture[str]
) -> None:
    await make_product(session)
    created = (await client.post("/invites", json=NEW_INVITE, headers=ADMIN)).json()
    code = created["code"]
    await client.post("/invites/lookup", json={"code": code})
    await client.post("/meetings", json={"invite_code": code, "role": "sales", "language": "en"})
    captured = capsys.readouterr()
    assert code not in captured.out
    assert code not in captured.err
    assert ADMIN_KEY not in captured.out + captured.err
