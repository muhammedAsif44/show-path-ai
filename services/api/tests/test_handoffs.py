"""Human join-in: the agent asks for a person, staff see live meetings and join the same room."""

import uuid
from urllib.parse import parse_qs, urlsplit

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.db.session import set_company
from showpath_api.models import Handoff, Meeting, Product, User
from tests.conftest import INTERNAL_TOKEN, FakeLiveKit, FakeQueue
from tests.helpers import make_product
from tests.test_auth import sign_in

AGENT = {"Authorization": f"Bearer {INTERNAL_TOKEN}"}


async def make_meeting(session: AsyncSession, product: Product, status: str = "created") -> Meeting:
    await set_company(session, product.company_id)
    meeting = Meeting(
        company_id=product.company_id,
        product_id=product.id,
        customer_name="Ravi Kumar",
        customer_email="ravi@example.com",
        language="en",
        room_name=f"room-{uuid.uuid4().hex[:8]}",
        status=status,
    )
    session.add(meeting)
    await session.commit()
    return meeting


def _ask(product: Product, reason: str = "asked_for_person") -> dict[str, object]:
    return {
        "product_id": str(product.id),
        "reason": reason,
        "last_question": "Call me on 9876543210 about my refund",
        "page_key": "invoices",
        "recent": [
            {"speaker": "customer", "text": "How do I get a refund? My phone is 9876543210"},
            {"speaker": "presenter", "text": "I'm not sure about that."},
        ],
    }


async def test_agent_asks_for_a_person_once(
    client: AsyncClient, session: AsyncSession, queue: FakeQueue
) -> None:
    product = await make_product(session)
    meeting = await make_meeting(session, product)
    url = f"/internal/meetings/{meeting.id}/handoffs"
    first = await client.post(url, json=_ask(product), headers=AGENT)
    assert first.status_code == 201
    second = await client.post(url, json=_ask(product, "frustrated"), headers=AGENT)
    assert second.status_code == 200
    assert second.json() == {"handoff_id": first.json()["handoff_id"], "already_open": True}
    assert len(queue.handoffs) == 1  # one alert, not two

    await set_company(session, product.company_id)
    handoff = await session.get(Handoff, uuid.UUID(first.json()["handoff_id"]))
    assert handoff is not None and handoff.status == "requested"
    assert "9876543210" not in handoff.summary + handoff.last_question  # blurred
    assert "customer: How do I get a refund?" in handoff.summary


async def test_internal_handoff_needs_the_service_token(
    client: AsyncClient, session: AsyncSession
) -> None:
    product = await make_product(session)
    meeting = await make_meeting(session, product)
    response = await client.post(f"/internal/meetings/{meeting.id}/handoffs", json=_ask(product))
    assert response.status_code == 401


async def test_live_list_shows_meetings_that_need_a_person_first(
    client: AsyncClient, session: AsyncSession
) -> None:
    product = await make_product(session)
    quiet = await make_meeting(session, product)
    asking = await make_meeting(session, product)
    ended = await make_meeting(session, product, status="ended")
    for m in (quiet, asking, ended):
        body = {"product_id": str(product.id)}
        await client.post(f"/internal/meetings/{m.id}/live", json=body, headers=AGENT)
    await client.post(f"/internal/meetings/{asking.id}/handoffs", json=_ask(product), headers=AGENT)

    await sign_in(client, session, product, "support")
    rows = (await client.get(f"/products/{product.id}/live")).json()
    assert [r["id"] for r in rows] == [str(asking.id), str(quiet.id)]  # ended is not live
    assert rows[0]["handoff"]["status"] == "requested"
    assert rows[0]["handoff"]["reason_text"] == "The customer asked for a person"
    assert rows[1]["handoff"] is None

    await sign_in(client, session, product, "editor")
    assert (await client.get(f"/products/{product.id}/live")).status_code == 403


async def test_staff_join_gets_a_pass_for_the_same_room(
    client: AsyncClient, session: AsyncSession, livekit: FakeLiveKit
) -> None:
    product = await make_product(session)
    meeting = await make_meeting(session, product, status="live")
    await sign_in(client, session, product, "support")
    response = await client.post(f"/products/{product.id}/meetings/{meeting.id}/join")
    assert response.status_code == 200
    url = urlsplit(response.json()["join_url"])
    assert url.path == "/staff" and url.query == ""  # the token is only after '#'
    fragment = parse_qs(url.fragment)
    assert fragment["token"] == [f"fake-staff-token-for-{meeting.room_name}"]
    assert fragment["url"] == [livekit.url]
    assert livekit.tokens[-1]["room_name"] == meeting.room_name
    assert livekit.tokens[-1]["identity"].startswith("staff-")

    meeting.status = "ended"
    await set_company(session, product.company_id)
    session.add(meeting)
    await session.commit()
    again = await client.post(f"/products/{product.id}/meetings/{meeting.id}/join")
    assert again.status_code == 409


async def test_another_company_cannot_see_or_join(
    client: AsyncClient, session: AsyncSession
) -> None:
    product = await make_product(session)
    meeting = await make_meeting(session, product, status="live")
    other = await make_product(session, slug="other")
    await sign_in(client, session, other, "owner")
    assert (await client.get(f"/products/{product.id}/live")).status_code == 404
    join = await client.post(f"/products/{product.id}/meetings/{meeting.id}/join")
    assert join.status_code == 404


async def test_staff_joined_then_ended(client: AsyncClient, session: AsyncSession) -> None:
    product = await make_product(session)
    meeting = await make_meeting(session, product, status="live")
    await sign_in(client, session, product, "support")
    user = await session.scalar(select(User).where(User.name == "support"))
    assert user is not None
    url = f"/internal/meetings/{meeting.id}/handoff-state"
    joined = {
        "product_id": str(product.id),
        "state": "joined",
        "staff_identity": f"staff-{user.id}",
    }
    assert (await client.post(url, json=joined, headers=AGENT)).status_code == 204

    rows = (await client.get(f"/products/{product.id}/live")).json()
    assert rows[0]["handoff"]["status"] == "joined"
    assert rows[0]["handoff"]["reason"] == "staff_joined"  # joined without being asked
    assert rows[0]["handoff"]["staff_name"] == "support"

    ended = {"product_id": str(product.id), "state": "ended"}
    assert (await client.post(url, json=ended, headers=AGENT)).status_code == 204
    rows = (await client.get(f"/products/{product.id}/meetings/{meeting.id}/handoffs")).json()
    assert [r["status"] for r in rows] == ["ended"]


async def test_meeting_end_closes_an_open_handoff(
    client: AsyncClient, session: AsyncSession
) -> None:
    product = await make_product(session)
    meeting = await make_meeting(session, product, status="live")
    await client.post(
        f"/internal/meetings/{meeting.id}/handoffs", json=_ask(product), headers=AGENT
    )
    end = {"product_id": str(product.id), "questions": []}
    response = await client.post(f"/internal/meetings/{meeting.id}/end", json=end, headers=AGENT)
    assert response.status_code == 202
    await set_company(session, product.company_id)
    statuses = await session.scalars(select(Handoff.status).where(Handoff.meeting_id == meeting.id))
    assert list(statuses) == ["ended"]
