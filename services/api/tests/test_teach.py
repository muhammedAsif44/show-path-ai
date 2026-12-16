"""Teach mode, using a recorded sample session (tests/fixtures/teach_session.json)."""

import base64
import json
import uuid
from pathlib import Path

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from showpath_api.schemas.teach import Written
from showpath_api.teach.builder import assemble, build_drafts, recording_text
from showpath_api.teach.grouping import Event, group
from tests.conftest import INTERNAL_TOKEN, FakeQueue
from tests.helpers import make_product
from tests.test_auth import sign_in

FIXTURE = Path(__file__).parent / "fixtures" / "teach_session.json"
AGENT = {"Authorization": f"Bearer {INTERNAL_TOKEN}"}
JPEG = base64.b64encode(b"\xff\xd8\xfffake").decode()

WRITTEN = Written.model_validate(
    {
        "pages": [
            {
                "page": 1,
                "title": "Booking details",
                "description": "One booking.",
                "elements": [{"element": 0, "purpose": "Adds money the guest paid."}],
            }
        ],
        "workflows": [
            {
                "name": "Record a payment",
                "description": "Add a payment to a booking.",
                "example_questions": ["How do I take money?"],
                "steps": [
                    {"click": 0, "narration": "Open the booking."},
                    {"click": 1, "narration": "Click Record Payment."},
                    {"click": 99, "narration": "An invented step."},
                ],
            }
        ],
    }
)


class FakeDrafter:
    def __init__(self) -> None:
        self.recording = ""

    async def write(self, system: str, recording: str) -> Written:
        self.recording = recording
        return WRITTEN


def events() -> list[Event]:
    return [Event(e["kind"], e["data"]) for e in json.loads(FIXTURE.read_text())]


def test_grouping_keeps_buttons_and_hides_private_data() -> None:
    session = group(events())
    assert [p.url for p in session.pages] == ["/bookings", "/bookings/:id"]
    # The row with a guest name and phone number is data, not a button.
    assert [e.name for p in session.pages for e in p.elements] == [
        "View booking",
        "Record Payment",
    ]
    text = recording_text(session)
    assert "9876543210" not in text and "ravi@example.com" not in text
    assert "Ravi Kumar" not in text


def test_the_ai_cannot_invent_steps() -> None:
    pages, flows = assemble(group(events()), WRITTEN)
    assert pages[0].title == "Reservations"  # the AI said nothing: the heading is used
    assert [s.target.text for s in flows[0].steps] == ["View booking", "Record Payment"]


async def test_session_to_published_task(
    client: AsyncClient,
    session: AsyncSession,
    sessions: async_sessionmaker[AsyncSession],
    queue: FakeQueue,
) -> None:
    product = await make_product(session)
    base = f"/products/{product.id}"
    await sign_in(client, session, product, "editor")
    link = (await client.post(f"{base}/teach")).json()["join_url"]
    code = link.rsplit("/", 1)[1]
    assert (await client.post("/invites/lookup", json={"code": code})).json()["mode"] == "teach"
    joined = await client.post("/meetings", json={"invite_code": code})
    assert joined.status_code == 201 and joined.json()["mode"] == "teach"
    meeting_id = joined.json()["meeting_id"]
    await sign_in(client, session, product, "owner")
    assert (await client.get(f"{base}/meetings")).json() == []  # not a customer meeting

    ids = {"product_id": str(product.id), "meeting_id": meeting_id}
    for event in json.loads(FIXTURE.read_text()):
        body = {**ids, **event}
        if event["kind"] == "snapshot":
            body["screenshot_b64"] = JPEG
        sent = await client.post("/internal/teach/events", json=body, headers=AGENT)
        assert sent.status_code == 204, sent.text
    assert (await client.post("/internal/teach/finish", json=ids, headers=AGENT)).status_code == 202
    [(built_id, company_id)] = queue.builds
    assert built_id == uuid.UUID(meeting_id)

    drafter = FakeDrafter()
    assert await build_drafts(sessions, lambda: drafter, built_id, company_id) == "ready"
    drafts = (await client.get(f"{base}/drafts")).json()
    assert [d["kind"] for d in drafts] == ["page", "page", "workflow"]
    assert drafts[0]["has_screenshot"]
    # Nothing is published by itself.
    assert (await client.get(f"{base}/pages")).json() == []
    assert (await client.post(f"{base}/publish")).json() == {
        "pages": 0,
        "workflows": 0,
        "skipped": [],
    }

    flow = drafts[2]
    await client.put(f"{base}/drafts/{flow['id']}", json={"data": flow["data"]})
    skipped = (await client.post(f"{base}/publish")).json()["skipped"]
    assert skipped and "Record a payment" in skipped[0]  # its pages are not accepted yet

    for draft in drafts[:2]:
        await client.put(f"{base}/drafts/{draft['id']}", json={"data": draft["data"]})
    result = (await client.post(f"{base}/publish")).json()
    assert result == {"pages": 2, "workflows": 1, "skipped": []}
    pages = (await client.get(f"{base}/pages")).json()
    assert {p["title"] for p in pages} == {"Reservations", "Booking details"}
    assert [w["name"] for w in (await client.get(f"{base}/workflows")).json()] == [
        "Record a payment"
    ]
    assert (await client.get(f"{base}/drafts")).json() == []


async def test_only_teach_sessions_are_recorded_and_support_is_blocked(
    client: AsyncClient, session: AsyncSession
) -> None:
    product = await make_product(session)
    body = {
        "product_id": str(product.id),
        "meeting_id": str(uuid.uuid4()),
        "kind": "speech",
        "data": {"text": "x"},
    }
    sent = await client.post("/internal/teach/events", json=body, headers=AGENT)
    assert sent.status_code == 404
    await sign_in(client, session, product, "support")
    assert (await client.post(f"/products/{product.id}/teach")).status_code == 403
