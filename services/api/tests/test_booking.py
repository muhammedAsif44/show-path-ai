"""Booking: free times, email code, confirmed link that only works around the booked time,
reminders sent once."""

import re
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from showpath_api.mailer.provider import MemoryEmail
from showpath_api.models import Availability
from showpath_api.services.booking import free_slots, send_due_reminders
from tests.helpers import make_product
from tests.test_auth import sign_in

EVERY_DAY = {d: [["00:00", "23:30"]] for d in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}


async def _open_booking(client: AsyncClient, session: AsyncSession) -> str:
    product = await make_product(session)
    await sign_in(client, session, product, "owner")
    body = {"timezone": "UTC", "slot_minutes": 30, "weekly": EVERY_DAY}
    saved = await client.put(f"/products/{product.id}/availability", json=body)
    assert saved.status_code == 200, saved.text
    assert saved.json()["book_url"].endswith(f"/book/{product.slug}")
    read = await client.get(f"/products/{product.id}/availability")
    assert read.json()["weekly"]["mon"] == [["00:00", "23:30"]]
    return product.slug


def _code(mailbox: MemoryEmail) -> str:
    found = re.search(r"\b(\d{6})\b", mailbox.sent[-1].text)
    assert found is not None
    return found.group(1)


async def _book(
    client: AsyncClient, slug: str, mailbox: MemoryEmail, index: int = 3
) -> dict[str, str]:
    page = (await client.get(f"/book/{slug}")).json()
    starts = page["slots"][index]
    person = {"name": "Ravi", "email": "Ravi@Example.com", "starts_at": starts}
    started = await client.post(f"/book/{slug}/start", json=person)
    assert started.status_code == 201, started.text
    booking_id = started.json()["booking_id"]
    wrong = {"booking_id": booking_id, "code": "000000" if _code(mailbox) != "000000" else "111111"}
    assert (await client.post(f"/book/{slug}/verify", json=wrong)).status_code == 409
    done = await client.post(
        f"/book/{slug}/verify", json={"booking_id": booking_id, "code": _code(mailbox)}
    )
    assert done.status_code == 200, done.text
    return {"starts": starts, **done.json()}


async def test_book_a_time_with_an_email_code(
    client: AsyncClient, session: AsyncSession, mailbox: MemoryEmail
) -> None:
    slug = await _open_booking(client, session)
    page = (await client.get(f"/book/{slug}")).json()
    first = datetime.fromisoformat(page["slots"][0])
    assert first >= datetime.now(UTC) + timedelta(minutes=59)  # not less than an hour away

    done = await _book(client, slug, mailbox)
    booked = mailbox.sent[-1]
    assert booked.to == "ravi@example.com" and "booked" in booked.subject.lower()
    ics = next(a for a in booked.attachments if a.filename == "invite.ics").content.decode()
    assert (
        "BEGIN:VEVENT" in ics
        and "DTSTART:" in ics
        and done["join_url"][:20] in ics.replace("\r\n ", "")
    )
    # The time is gone for the next person, and a second booking of it is refused.
    page = (await client.get(f"/book/{slug}")).json()
    assert done["starts"] not in page["slots"]
    again = {"name": "X", "email": "x@example.com", "starts_at": done["starts"]}
    assert (await client.post(f"/book/{slug}/start", json=again)).status_code == 409


async def test_booked_link_only_works_around_the_booked_time(
    client: AsyncClient, session: AsyncSession, mailbox: MemoryEmail, owner_engine: AsyncEngine
) -> None:
    slug = await _open_booking(client, session)
    done = await _book(client, slug, mailbox)
    code = done["join_url"].rsplit("/", 1)[1]

    # Too early: the join page learns when it opens, and joining is refused.
    lookup = (await client.post("/invites/lookup", json={"code": code})).json()
    assert lookup["opens_at"] is not None and lookup["needs_role"] is True
    join = {"invite_code": code, "language": "en", "role": "accountant"}
    early = await client.post("/meetings", json=join)
    assert early.status_code == 409 and "opens at" in early.json()["detail"]

    async with owner_engine.begin() as conn:  # move the booking to "starting in 5 minutes"
        await conn.execute(
            text(
                "UPDATE invites SET starts_at = now() + interval '5 minutes', "
                "expires_at = now() + interval '65 minutes'"
            )
        )
    assert (await client.post("/meetings", json=join)).status_code == 201

    async with owner_engine.begin() as conn:  # long after the end: the link is dead
        await conn.execute(text("UPDATE invites SET expires_at = now() - interval '1 minute'"))
        await conn.execute(text("UPDATE meetings SET status = 'ended'"))
    assert (await client.post("/meetings", json=join)).status_code == 404


async def test_code_can_be_wrong_only_a_few_times(
    client: AsyncClient, session: AsyncSession, mailbox: MemoryEmail
) -> None:
    slug = await _open_booking(client, session)
    page = (await client.get(f"/book/{slug}")).json()
    person = {"name": "R", "email": "r@example.com", "starts_at": page["slots"][0]}
    booking_id = (await client.post(f"/book/{slug}/start", json=person)).json()["booking_id"]
    right = _code(mailbox)
    wrong = "123456" if right != "123456" else "654321"
    for _ in range(5):
        body = {"booking_id": booking_id, "code": wrong}
        await client.post(f"/book/{slug}/verify", json=body)
    late = await client.post(f"/book/{slug}/verify", json={"booking_id": booking_id, "code": right})
    assert late.status_code == 409 and "expired" in late.json()["detail"]


async def test_no_booking_page_without_hours(client: AsyncClient, session: AsyncSession) -> None:
    await make_product(session)
    assert (await client.get("/book/orvynpms")).status_code == 404
    assert (await client.get("/book/nothing")).status_code == 404


async def test_reminders_go_out_once_each(
    client: AsyncClient,
    session: AsyncSession,
    mailbox: MemoryEmail,
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    slug = await _open_booking(client, session)
    done = await _book(client, slug, mailbox, index=0)
    starts = datetime.fromisoformat(done["starts"])
    outbox = MemoryEmail()

    # Booked about an hour ahead: the 24-hour reminder is already covered by the booking email.
    assert await send_due_reminders(sessions, outbox, starts - timedelta(hours=20)) == 0
    assert await send_due_reminders(sessions, outbox, starts - timedelta(minutes=10)) == 1
    assert "15 minutes" in outbox.sent[-1].html
    assert await send_due_reminders(sessions, outbox, starts - timedelta(minutes=5)) == 0


def test_slots_follow_the_company_time_zone() -> None:
    hours = Availability(
        timezone="Asia/Kolkata", slot_minutes=60, weekly={"mon": [["10:00", "12:00"]]}
    )
    monday_morning = datetime(2026, 12, 14, 0, 0, tzinfo=UTC)  # a Monday, 05:30 in India
    slots = free_slots(hours, set(), monday_morning, days_ahead=0)
    assert [s.strftime("%H:%M") for s in slots] == ["04:30", "05:30"]  # 10:00 and 11:00 IST
    assert free_slots(hours, {slots[0]}, monday_morning, days_ahead=0) == [slots[1]]
