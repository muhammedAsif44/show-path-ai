"""The recap after a meeting: our own content only, never the customer's screen."""

import uuid
from io import BytesIO

from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from showpath_api.db.session import set_company
from showpath_api.knowledge.storage import MemoryStorage
from showpath_api.mailer.ics import calendar_invite
from showpath_api.mailer.provider import MemoryEmail, build_message
from showpath_api.models import Meeting, PageCard, Workflow, WorkflowStep
from showpath_api.recap.build import send_recap
from tests.conftest import INTERNAL_TOKEN, FakeQueue
from tests.helpers import make_product
from tests.test_auth import sign_in

AGENT = {"Authorization": f"Bearer {INTERNAL_TOKEN}"}


def _jpeg(colour: str) -> bytes:
    out = BytesIO()
    Image.new("RGB", (40, 20), colour).save(out, "JPEG")
    return out.getvalue()


OUR_PICTURE = _jpeg("violet")  # our page card screenshot
CUSTOMER_PICTURE = b"\xff\xd8\xff a picture of the customer's screen"


async def _meeting_with_a_task(
    client: AsyncClient, session: AsyncSession, storage: MemoryStorage
) -> tuple[str, str, uuid.UUID]:
    product = await make_product(session)
    await sign_in(client, session, product, "owner")
    await set_company(session, product.company_id)
    page = PageCard(
        company_id=product.company_id,
        product_id=product.id,
        key="bookings",
        url_pattern="/bookings",
        title="Bookings",
        screenshot_key="pages/bookings.jpg",
    )
    workflow = Workflow(
        company_id=product.company_id,
        product_id=product.id,
        key="create-booking",
        name="Create a booking",
    )
    session.add_all([page, workflow])
    await session.flush()
    session.add(
        WorkflowStep(
            company_id=product.company_id,
            product_id=product.id,
            workflow_id=workflow.id,
            step_order=1,
            key="s1",
            page_id=page.id,
            target={"text": "New Booking", "role": "button"},
            narration={"en": "Click New Booking."},
        )
    )
    await session.commit()
    await storage.put("pages/bookings.jpg", OUR_PICTURE, "image/jpeg")
    # Something that must never get into a recap (as if a screen picture had been stored).
    await storage.put(f"{product.company_id}/teach/screen.jpg", CUSTOMER_PICTURE, "image/jpeg")

    link = {"customer_name": "Ravi", "customer_email": "ravi@example.com"}
    code = (await client.post(f"/products/{product.id}/invites", json=link)).json()["code"]
    join = {"invite_code": code, "language": "en", "role": "accountant"}
    meeting_id = (await client.post("/meetings", json=join)).json()["meeting_id"]
    for kind in ("workflow_done", "practice_done"):
        event = {
            "product_id": str(product.id),
            "meeting_id": meeting_id,
            "kind": kind,
            "workflow": "create-booking",
        }
        assert (
            await client.post("/internal/guide-events", json=event, headers=AGENT)
        ).status_code == 201
    return str(product.id), meeting_id, product.company_id


async def test_meeting_end_sends_a_recap_with_only_our_content(
    client: AsyncClient,
    session: AsyncSession,
    storage: MemoryStorage,
    queue: FakeQueue,
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    product_id, meeting_id, company_id = await _meeting_with_a_task(client, session, storage)
    questions = [
        {
            "question": "Can I email ravi@example.com the invoice for 98765 43210?",
            "answer": "Yes. Open Invoices and press Send.",
        }
    ]
    body = {"product_id": product_id, "questions": questions}
    end = await client.post(f"/internal/meetings/{meeting_id}/end", json=body, headers=AGENT)
    assert end.status_code == 202
    assert queue.recaps == [(uuid.UUID(meeting_id), company_id)]
    async with sessions() as s:
        await set_company(s, company_id)
        meeting = await s.scalar(select(Meeting).where(Meeting.id == uuid.UUID(meeting_id)))
        assert meeting is not None and meeting.status == "ended" and meeting.ended_at is not None

    mailbox = MemoryEmail()
    assert await send_recap(sessions, storage, mailbox, uuid.UUID(meeting_id), company_id) == "sent"
    email = mailbox.sent[0]
    assert email.to == "ravi@example.com"
    assert "Create a booking" in email.html and "Click New Booking." in email.html
    assert "You did it yourself" in email.html
    # Blurred: no email address or phone number from the conversation.
    assert "ravi@example.com" not in email.html and "98765" not in email.html
    assert "[email]" in email.html
    pictures = [a.content for a in email.attachments if a.mime.startswith("image/")]
    assert pictures == [OUR_PICTURE]  # only our page card, never the customer's screen
    pdf = next(a for a in email.attachments if a.mime == "application/pdf").content
    assert pdf.startswith(b"%PDF") and len(pdf) > 1000
    assert CUSTOMER_PICTURE not in bytes(build_message(email, "x@example.com"))

    # A second run does not send it twice.
    assert await send_recap(sessions, storage, mailbox, uuid.UUID(meeting_id), company_id) == (
        "already sent"
    )
    assert len(mailbox.sent) == 1


async def test_end_needs_the_agent_token(client: AsyncClient, session: AsyncSession) -> None:
    product = await make_product(session)
    body = {"product_id": str(product.id)}
    assert (
        await client.post(f"/internal/meetings/{uuid.uuid4()}/end", json=body)
    ).status_code == 401
    missing = await client.post(f"/internal/meetings/{uuid.uuid4()}/end", json=body, headers=AGENT)
    assert missing.status_code == 404


def test_calendar_invite_is_valid_text() -> None:
    from datetime import UTC, datetime

    ics = calendar_invite(
        "b1",
        datetime(2026, 12, 18, 4, 30, tzinfo=UTC),
        datetime(2026, 12, 18, 5, 0, tzinfo=UTC),
        "Orvyn PMS onboarding, part 1",
        "Join here",
        "https://meet.test/join/abc",
        "no-reply@showpath.local",
        "ravi@example.com",
    ).decode()
    assert "DTSTART:20261218T043000Z" in ics and "DTEND:20261218T050000Z" in ics
    assert "SUMMARY:Orvyn PMS onboarding\\, part 1" in ics
    assert all(len(line) <= 75 for line in ics.split("\r\n"))
