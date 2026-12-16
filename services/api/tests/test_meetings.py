import uuid

from httpx import AsyncClient
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.models import Invite, Meeting
from tests.conftest import FakeLiveKit
from tests.helpers import make_invite, make_product


async def count_meetings(session: AsyncSession) -> int:
    return int(await session.scalar(select(func.count()).select_from(Meeting)) or 0)


async def test_join_creates_meeting_token_and_dispatch(
    client: AsyncClient, session: AsyncSession, livekit: FakeLiveKit
) -> None:
    product = await make_product(session)
    invite = await make_invite(session, role="accountant", language="en")

    response = await client.post("/meetings", json={"invite_code": invite.code})
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"meeting_id", "livekit_url", "token", "mode", "presenter_name"}
    assert body["livekit_url"] == "wss://fake.livekit.example"
    assert body["token"].startswith("fake-token-for-meeting-")

    meeting = await session.get(Meeting, uuid.UUID(body["meeting_id"]))
    assert meeting is not None
    assert meeting.status == "created"
    assert meeting.company_id == product.company_id
    assert meeting.product_id == product.id
    assert meeting.invite_id == invite.invite_id
    assert meeting.customer_name == "Ravi Kumar"
    assert meeting.customer_email == "ravi@example.com"
    assert meeting.role == "accountant"
    assert meeting.language == "en"
    assert meeting.room_name == f"meeting-{meeting.id}"

    # The token is for this room, and the identity holds no personal data
    assert livekit.tokens == [
        {
            "identity": f"customer-{meeting.id}",
            "name": "Ravi Kumar",
            "room_name": meeting.room_name,
        }
    ]
    # The agent is dispatched to the same room, and knows the role
    assert livekit.dispatches == [
        {
            "room_name": meeting.room_name,
            "metadata": {
                "meeting_id": str(meeting.id),
                "product_id": str(product.id),
                "company_id": str(product.company_id),
                "language": "en",
                "role": "accountant",
            },
        }
    ]


async def test_response_never_contains_a_secret(client: AsyncClient, session: AsyncSession) -> None:
    await make_product(session)
    invite = await make_invite(session)
    response = await client.post("/meetings", json={"invite_code": invite.code})
    assert "secret" not in response.text.lower()


async def test_customer_fills_in_role_and_language_when_invite_has_none(
    client: AsyncClient, session: AsyncSession, livekit: FakeLiveKit
) -> None:
    await make_product(session)
    invite = await make_invite(session, role=None, language=None)

    # Role missing -> 422 and nothing happens
    missing = await client.post("/meetings", json={"invite_code": invite.code, "language": "hi"})
    assert missing.status_code == 422
    assert "role" in missing.json()["detail"]
    assert livekit.dispatches == []

    ok = await client.post(
        "/meetings",
        json={"invite_code": invite.code, "language": "hi", "role": "sales"},
    )
    assert ok.status_code == 201
    meeting = await session.get(Meeting, uuid.UUID(ok.json()["meeting_id"]))
    assert meeting is not None
    assert (meeting.role, meeting.language) == ("sales", "hi")


async def test_company_role_wins_over_customer_choice(
    client: AsyncClient, session: AsyncSession
) -> None:
    await make_product(session)
    invite = await make_invite(session, role="accountant")
    response = await client.post("/meetings", json={"invite_code": invite.code, "role": "sales"})
    meeting = await session.get(Meeting, uuid.UUID(response.json()["meeting_id"]))
    assert meeting is not None
    assert meeting.role == "accountant"


async def test_customer_may_change_name_and_language_but_never_email(
    client: AsyncClient, session: AsyncSession
) -> None:
    await make_product(session)
    invite = await make_invite(session)
    response = await client.post(
        "/meetings", json={"invite_code": invite.code, "customer_name": "Ravi K", "language": "ml"}
    )
    meeting = await session.get(Meeting, uuid.UUID(response.json()["meeting_id"]))
    assert meeting is not None
    assert (meeting.customer_name, meeting.language) == ("Ravi K", "ml")
    assert meeting.customer_email == "ravi@example.com"
    # The browser cannot send an email at all
    sneaky = await client.post(
        "/meetings", json={"invite_code": invite.code, "customer_email": "boss@evil.example"}
    )
    assert sneaky.status_code == 422


async def test_bad_codes_are_404_with_no_hints(
    client: AsyncClient, session: AsyncSession, livekit: FakeLiveKit
) -> None:
    await make_product(session)
    valid = await make_invite(session)
    expired = await make_invite(session)
    await session.execute(
        update(Invite)
        .where(Invite.id == expired.invite_id)
        .values(expires_at=func.now() - func.make_interval(0, 0, 0, 1))
    )
    await session.commit()

    answers = set()
    for code in ("x" * 43, valid.code[:-1] + "!", expired.code):
        response = await client.post("/meetings", json={"invite_code": code})
        assert response.status_code == 404
        answers.add(response.text)
    assert len(answers) == 1  # unknown, altered and expired look exactly the same
    assert await count_meetings(session) == 0
    assert livekit.dispatches == []


async def test_old_style_request_with_product_slug_is_rejected(
    client: AsyncClient, session: AsyncSession
) -> None:
    await make_product(session)
    response = await client.post(
        "/meetings",
        json={
            "product_slug": "orvynpms",
            "customer_name": "Ravi",
            "customer_email": "ravi@example.com",
            "language": "en",
        },
    )
    assert response.status_code == 422
    assert await count_meetings(session) == 0


async def test_bad_input_is_422(client: AsyncClient, session: AsyncSession) -> None:
    await make_product(session)
    invite = await make_invite(session)
    for change in ({"language": "fr"}, {"role": "no such role!"}, {"customer_name": "   "}):
        response = await client.post("/meetings", json={"invite_code": invite.code, **change})
        assert response.status_code == 422, change
    assert (await client.post("/meetings", json={})).status_code == 422
    assert await count_meetings(session) == 0


async def test_livekit_failure_is_502_and_nothing_is_saved(
    client: AsyncClient, session: AsyncSession, livekit: FakeLiveKit
) -> None:
    await make_product(session)
    invite = await make_invite(session)
    livekit.fail = True
    response = await client.post("/meetings", json={"invite_code": invite.code})
    assert response.status_code == 502
    assert "fake outage" not in response.text  # internal details are not shown to the browser
    assert await count_meetings(session) == 0
    # After the outage the same invite works again
    livekit.fail = False
    assert (await client.post("/meetings", json={"invite_code": invite.code})).status_code == 201


async def test_rejoin_gives_new_token_for_same_room_without_a_second_agent(
    client: AsyncClient, session: AsyncSession, livekit: FakeLiveKit
) -> None:
    await make_product(session)
    invite = await make_invite(session)
    first = (await client.post("/meetings", json={"invite_code": invite.code})).json()
    second = (await client.post("/meetings", json={"invite_code": invite.code})).json()
    assert second["meeting_id"] == first["meeting_id"]
    assert len(livekit.tokens) == 2
    assert len(livekit.dispatches) == 1  # the AI is not sent twice
    assert await count_meetings(session) == 1


async def test_after_a_meeting_ended_the_invite_starts_a_new_one(
    client: AsyncClient, session: AsyncSession, livekit: FakeLiveKit
) -> None:
    await make_product(session)
    invite = await make_invite(session)
    first = (await client.post("/meetings", json={"invite_code": invite.code})).json()
    await session.execute(
        update(Meeting).where(Meeting.id == uuid.UUID(first["meeting_id"])).values(status="ended")
    )
    await session.commit()
    second = (await client.post("/meetings", json={"invite_code": invite.code})).json()
    assert second["meeting_id"] != first["meeting_id"]
    assert len(livekit.dispatches) == 2


async def test_get_meeting(client: AsyncClient, session: AsyncSession) -> None:
    await make_product(session)
    invite = await make_invite(session, role="sales")
    created = (await client.post("/meetings", json={"invite_code": invite.code})).json()
    response = await client.get(f"/meetings/{created['meeting_id']}")
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == created["meeting_id"]
    assert body["status"] == "created"
    assert body["product_slug"] == "orvynpms"
    assert body["role"] == "sales"
    assert body["room_name"] == f"meeting-{created['meeting_id']}"
    assert body["ended_at"] is None
    # No personal data on this endpoint (it has no login yet)
    assert "customer_email" not in body
    assert "customer_name" not in body


async def test_get_unknown_meeting_is_404(client: AsyncClient) -> None:
    assert (await client.get(f"/meetings/{uuid.uuid4()}")).status_code == 404


async def test_get_meeting_with_bad_id_is_422(client: AsyncClient) -> None:
    assert (await client.get("/meetings/not-a-uuid")).status_code == 422
