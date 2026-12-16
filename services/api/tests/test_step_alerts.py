"""POST /internal/step-alerts and /internal/guide-events (written by the agent's GuideEngine)."""

import uuid

from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from showpath_api.db.session import set_company
from showpath_api.models import GuideEvent, Meeting, Product, StepAlert
from tests.conftest import INTERNAL_TOKEN
from tests.helpers import make_product
from tests.knowledge_helpers import add_pages_and_workflow

AUTH = {"Authorization": f"Bearer {INTERNAL_TOKEN}"}


async def make_meeting(session: AsyncSession, product: Product) -> Meeting:
    meeting = Meeting(
        company_id=product.company_id,
        product_id=product.id,
        customer_name="Ravi",
        customer_email="ravi@example.com",
        language="en",
        room_name=f"meeting-{uuid.uuid4()}",
    )
    session.add(meeting)
    await session.commit()
    return meeting


async def count(sessions: async_sessionmaker[AsyncSession], product: Product, model: type) -> int:
    async with sessions() as s:
        await set_company(s, product.company_id)
        return int(await s.scalar(select(func.count()).select_from(model)) or 0)


async def test_step_alert_is_saved_and_repeats_are_merged(
    client: AsyncClient, session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
) -> None:
    product = await make_product(session)
    await add_pages_and_workflow(sessions, product)
    body = {
        "product_id": str(product.id),
        "workflow": "create-invoice",
        "step_id": "s2",
        "reason": "button 'New Invoice' not found on the page",
    }
    first = await client.post("/internal/step-alerts", json=body, headers=AUTH)
    assert first.status_code == 201
    again = await client.post("/internal/step-alerts", json=body, headers=AUTH)
    assert again.json()["id"] == first.json()["id"]  # same alert within the hour: stored once
    assert await count(sessions, product, StepAlert) == 1
    other = await client.post("/internal/step-alerts", json={**body, "step_id": "s1"}, headers=AUTH)
    assert other.json()["id"] != first.json()["id"]
    assert await count(sessions, product, StepAlert) == 2


async def test_step_alert_checks_token_workflow_and_input(
    client: AsyncClient, session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
) -> None:
    product = await make_product(session)
    await add_pages_and_workflow(sessions, product)
    body = {
        "product_id": str(product.id),
        "workflow": "create-invoice",
        "step_id": "s1",
        "reason": "x",
    }
    assert (await client.post("/internal/step-alerts", json=body)).status_code == 401
    unknown = {**body, "workflow": "nope"}
    assert (
        await client.post("/internal/step-alerts", json=unknown, headers=AUTH)
    ).status_code == 404
    empty = {**body, "reason": " "}
    assert (await client.post("/internal/step-alerts", json=empty, headers=AUTH)).status_code == 422
    extra = {**body, "company_id": str(uuid.uuid4())}
    assert (await client.post("/internal/step-alerts", json=extra, headers=AUTH)).status_code == 422


async def test_guide_event_is_saved_for_the_meeting_of_that_product(
    client: AsyncClient, session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
) -> None:
    product = await make_product(session)
    meeting = await make_meeting(session, product)
    body = {
        "product_id": str(product.id),
        "meeting_id": str(meeting.id),
        "kind": "wrong_click",
        "workflow": "create-invoice",
        "step_id": "s2",
        "detail": "clicked a different button",
    }
    response = await client.post("/internal/guide-events", json=body, headers=AUTH)
    assert response.status_code == 201
    async with sessions() as s:
        await set_company(s, product.company_id)
        event = await s.get(GuideEvent, uuid.UUID(response.json()["id"]))
        assert event is not None and event.kind == "wrong_click" and event.step_id == "s2"


async def test_guide_event_rejects_unknown_kind_and_foreign_meeting(
    client: AsyncClient, session: AsyncSession
) -> None:
    product = await make_product(session, slug="one")
    other = await make_product(session, slug="two")
    foreign = await make_meeting(session, other)
    base = {"product_id": str(product.id), "meeting_id": str(foreign.id), "kind": "click"}
    assert (await client.post("/internal/guide-events", json=base, headers=AUTH)).status_code == 404
    bad_kind = {**base, "kind": "hack"}
    assert (
        await client.post("/internal/guide-events", json=bad_kind, headers=AUTH)
    ).status_code == 422
