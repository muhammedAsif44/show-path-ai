"""Transcripts (with the company's retention days) and turning staff answers into knowledge."""

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from showpath_api.db.session import set_company
from showpath_api.models import Chunk, Company, Product
from showpath_api.services.transcripts import delete_old_transcripts
from tests.conftest import INTERNAL_TOKEN
from tests.helpers import make_product
from tests.test_auth import sign_in
from tests.test_handoffs import make_meeting

AGENT = {"Authorization": f"Bearer {INTERNAL_TOKEN}"}


def _batch(product: Product, when: datetime) -> dict[str, object]:
    ms = int(when.timestamp() * 1000)
    return {
        "product_id": str(product.id),
        "lines": [
            {
                "speaker": "customer",
                "name": "Ravi",
                "text": "Mail me at ravi@example.com",
                "at_ms": ms,
            },
            {"speaker": "presenter", "name": "Maya", "text": "I'm not sure.", "at_ms": ms + 1},
            {
                "speaker": "staff",
                "name": "Anu",
                "text": "Refunds are under Billing.",
                "at_ms": ms + 2,
            },
        ],
    }


async def _retention(session: AsyncSession, product: Product, days: int) -> None:
    company = await session.get(Company, product.company_id)
    assert company is not None
    company.transcript_retention_days = days
    await session.commit()


async def test_transcript_is_saved_blurred_and_shown_in_order(
    client: AsyncClient, session: AsyncSession
) -> None:
    product = await make_product(session)
    meeting = await make_meeting(session, product)
    url = f"/internal/meetings/{meeting.id}/transcript"
    response = await client.post(url, json=_batch(product, datetime.now(UTC)), headers=AGENT)
    assert response.status_code == 204

    await sign_in(client, session, product, "support")
    view = (await client.get(f"/products/{product.id}/meetings/{meeting.id}/transcript")).json()
    assert view["retention_days"] == 90
    assert [line["speaker"] for line in view["lines"]] == ["customer", "presenter", "staff"]
    assert view["lines"][0]["text"] == "Mail me at [email]"


async def test_retention_zero_saves_nothing(client: AsyncClient, session: AsyncSession) -> None:
    product = await make_product(session)
    await _retention(session, product, 0)
    meeting = await make_meeting(session, product)
    url = f"/internal/meetings/{meeting.id}/transcript"
    await client.post(url, json=_batch(product, datetime.now(UTC)), headers=AGENT)
    await sign_in(client, session, product, "owner")
    view = (await client.get(f"/products/{product.id}/meetings/{meeting.id}/transcript")).json()
    assert view["lines"] == []


async def test_old_transcripts_are_deleted(
    client: AsyncClient, session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
) -> None:
    product = await make_product(session)
    meeting = await make_meeting(session, product)
    url = f"/internal/meetings/{meeting.id}/transcript"
    now = datetime.now(UTC)
    await client.post(url, json=_batch(product, now - timedelta(days=40)), headers=AGENT)
    await client.post(url, json=_batch(product, now), headers=AGENT)
    await _retention(session, product, 30)
    assert await delete_old_transcripts(sessions, now) == 3  # only the 40-day-old lines
    await sign_in(client, session, product, "owner")
    view = (await client.get(f"/products/{product.id}/meetings/{meeting.id}/transcript")).json()
    assert len(view["lines"]) == 3


async def test_only_managers_change_retention(client: AsyncClient, session: AsyncSession) -> None:
    product = await make_product(session)
    await sign_in(client, session, product, "support")
    assert (await client.get("/company/settings")).json() == {
        "transcript_retention_days": 90,
        "human_onboarding_hours": 2.0,
    }
    body = {"transcript_retention_days": 7}
    assert (await client.put("/company/settings", json=body)).status_code == 403
    await sign_in(client, session, product, "admin")
    assert (await client.put("/company/settings", json=body)).json()[
        "transcript_retention_days"
    ] == 7
    too_long = {"transcript_retention_days": 99999}
    assert (await client.put("/company/settings", json=too_long)).status_code == 422


async def test_staff_answer_becomes_searchable_after_review(
    client: AsyncClient, session: AsyncSession
) -> None:
    product = await make_product(session)
    meeting = await make_meeting(session, product)
    await sign_in(client, session, product, "support")
    base = f"/products/{product.id}/suggestions"
    created = await client.post(
        base,
        json={
            "meeting_id": str(meeting.id),
            "question": "How do I get a refund?",
            "answer": "Open Billing, pick the invoice and press Refund. Call 9876543210.",
        },
    )
    assert created.status_code == 201
    suggestion = created.json()
    assert suggestion["status"] == "pending"
    assert "9876543210" not in suggestion["answer"]
    # Support can suggest but not approve.
    assert (await client.post(f"{base}/{suggestion['id']}/approve")).status_code == 403

    await set_company(session, product.company_id)
    assert await session.scalar(select(Chunk).where(Chunk.kind == "answer")) is None

    await sign_in(client, session, product, "editor")
    assert [s["id"] for s in (await client.get(base)).json()] == [suggestion["id"]]
    approved = await client.post(f"{base}/{suggestion['id']}/approve")
    assert approved.json()["status"] == "approved"

    found = await client.post(
        "/internal/knowledge/search",
        json={"product_id": str(product.id), "question": "refund invoice billing"},
        headers=AGENT,
    )
    assert found.status_code == 200, found.text
    texts = [r["text"] for r in found.json()["results"]]
    assert any("press Refund" in t for t in texts)

    rejected = await client.post(f"{base}/{suggestion['id']}/reject")
    assert rejected.json()["status"] == "rejected"
    await set_company(session, product.company_id)
    assert await session.scalar(select(Chunk).where(Chunk.kind == "answer")) is None
