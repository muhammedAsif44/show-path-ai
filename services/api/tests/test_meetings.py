import uuid

from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.models import Company, Meeting, Product
from tests.conftest import FakeLiveKit

VALID = {
    "product_slug": "tecbooks",
    "customer_name": "Ravi Kumar",
    "customer_email": "ravi@example.com",
    "language": "en",
}


async def make_product(session: AsyncSession, slug: str = "tecbooks") -> Product:
    company = Company(name="TecBooks Inc")
    session.add(company)
    await session.flush()
    product = Product(
        company_id=company.id, name="TecBooks", slug=slug, domains=["app.tecbooks.com"]
    )
    session.add(product)
    await session.commit()
    return product


async def count_meetings(session: AsyncSession) -> int:
    return int(await session.scalar(select(func.count()).select_from(Meeting)) or 0)


async def test_create_meeting_returns_id_url_and_token(
    client: AsyncClient, session: AsyncSession, livekit: FakeLiveKit
) -> None:
    product = await make_product(session)
    response = await client.post("/meetings", json=VALID)
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"meeting_id", "livekit_url", "token"}
    assert body["livekit_url"] == "wss://fake.livekit.example"
    assert body["token"].startswith("fake-token-for-meeting-")

    meeting = await session.get(Meeting, uuid.UUID(body["meeting_id"]))
    assert meeting is not None
    assert meeting.status == "created"
    assert meeting.company_id == product.company_id
    assert meeting.product_id == product.id
    assert meeting.customer_email == "ravi@example.com"
    assert meeting.room_name == f"meeting-{meeting.id}"

    # The token is for this room, and the identity holds no personal data
    assert livekit.tokens == [
        {
            "identity": f"customer-{meeting.id}",
            "name": "Ravi Kumar",
            "room_name": meeting.room_name,
        }
    ]
    # The agent is dispatched to the same room with the right metadata
    assert livekit.dispatches == [
        {
            "room_name": meeting.room_name,
            "metadata": {
                "meeting_id": str(meeting.id),
                "product_id": str(product.id),
                "language": "en",
            },
        }
    ]


async def test_response_never_contains_a_secret(client: AsyncClient, session: AsyncSession) -> None:
    await make_product(session)
    response = await client.post("/meetings", json=VALID)
    assert "secret" not in response.text.lower()


async def test_unknown_product_is_404_and_nothing_is_saved(
    client: AsyncClient, session: AsyncSession, livekit: FakeLiveKit
) -> None:
    response = await client.post("/meetings", json=VALID)
    assert response.status_code == 404
    assert await count_meetings(session) == 0
    assert livekit.dispatches == []


async def test_bad_input_is_422(client: AsyncClient, session: AsyncSession) -> None:
    await make_product(session)
    for change in (
        {"language": "fr"},
        {"customer_email": "not-an-email"},
        {"customer_name": "   "},
        {"product_slug": ""},
    ):
        response = await client.post("/meetings", json={**VALID, **change})
        assert response.status_code == 422, change
    missing = {k: v for k, v in VALID.items() if k != "customer_name"}
    assert (await client.post("/meetings", json=missing)).status_code == 422
    assert (await client.post("/meetings", json={**VALID, "extra": 1})).status_code == 422
    assert await count_meetings(session) == 0


async def test_livekit_failure_is_502_and_nothing_is_saved(
    client: AsyncClient, session: AsyncSession, livekit: FakeLiveKit
) -> None:
    await make_product(session)
    livekit.fail = True
    response = await client.post("/meetings", json=VALID)
    assert response.status_code == 502
    assert "fake outage" not in response.text  # internal details are not shown to the browser
    assert await count_meetings(session) == 0


async def test_get_meeting(client: AsyncClient, session: AsyncSession) -> None:
    await make_product(session)
    created = (await client.post("/meetings", json={**VALID, "language": "hi"})).json()
    response = await client.get(f"/meetings/{created['meeting_id']}")
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == created["meeting_id"]
    assert body["status"] == "created"
    assert body["product_slug"] == "tecbooks"
    assert body["language"] == "hi"
    assert body["room_name"] == f"meeting-{created['meeting_id']}"
    assert body["ended_at"] is None
    # No personal data on this endpoint (it has no login yet)
    assert "customer_email" not in body
    assert "customer_name" not in body


async def test_get_unknown_meeting_is_404(client: AsyncClient) -> None:
    assert (await client.get(f"/meetings/{uuid.uuid4()}")).status_code == 404


async def test_get_meeting_with_bad_id_is_422(client: AsyncClient) -> None:
    assert (await client.get("/meetings/not-a-uuid")).status_code == 422
