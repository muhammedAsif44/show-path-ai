"""Booking a meeting time. No HTTP code in here.

1. free_slots: the company's weekly hours (in its time zone), cut into slots, minus taken ones.
2. start: the customer picks a slot and gives name + email -> a pending booking and a 6-digit
   code by email (proves the email is theirs).
3. verify: the right code -> the booking is confirmed, a personal invite is made that only works
   around the booked time, and an email with a calendar invite (.ics) goes out.
4. send_due_reminders: called every minute by the worker; sends the 24-hour and 15-minute
   reminders once each.

Callers set the company first (Row-Level Security).
"""

import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from showpath_api.config import Settings, get_settings
from showpath_api.db.session import set_company
from showpath_api.logging import get_logger
from showpath_api.mailer.ics import calendar_invite
from showpath_api.mailer.provider import Attachment, Email, EmailError, EmailProvider
from showpath_api.mailer.templates import booked_email, code_email, reminder_email
from showpath_api.models import Availability, Booking, Invite, Product
from showpath_api.services.invites import hash_code, new_code

log = get_logger()

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
LEAD = timedelta(hours=1)  # no booking for a time less than an hour away
MAX_TRIES = 5  # wrong codes before the booking is dropped
MAX_PENDING_PER_EMAIL = 3  # code emails per address per hour (stops spamming someone)


class BookingError(Exception):
    """A plain reason for the customer."""


@dataclass
class Confirmed:
    booking: Booking
    join_url: str


def _parse(value: str) -> time:
    hours, minutes = value.split(":")
    return time(int(hours), int(minutes))


def free_slots(
    availability: Availability, taken: set[datetime], now: datetime, days_ahead: int
) -> list[datetime]:
    """Start times (UTC) of every free slot from now until days_ahead days later."""
    zone = ZoneInfo(availability.timezone)
    step = timedelta(minutes=availability.slot_minutes)
    today = now.astimezone(zone).date()
    slots: list[datetime] = []
    for offset in range(days_ahead + 1):
        day = today + timedelta(days=offset)
        for start_text, end_text in availability.weekly.get(DAYS[day.weekday()], []):
            start = datetime.combine(day, _parse(start_text), zone)
            end = datetime.combine(day, _parse(end_text), zone)
            while start + step <= end:
                moment = start.astimezone(UTC)
                if moment >= now + LEAD and moment not in taken:
                    slots.append(moment)
                start += step
    return sorted(slots)


async def _taken(session: AsyncSession, product_id: uuid.UUID, now: datetime) -> set[datetime]:
    rows = await session.scalars(
        select(Booking.starts_at).where(
            Booking.product_id == product_id,
            Booking.status == "confirmed",
            Booking.starts_at >= now,
        )
    )
    return {r.astimezone(UTC) for r in rows}


async def slots_for(session: AsyncSession, product: Product, now: datetime) -> list[datetime]:
    availability = await session.get(Availability, product.id)
    if availability is None or not product.is_live:
        return []
    taken = await _taken(session, product.id, now)
    return free_slots(availability, taken, now, get_settings().booking_days_ahead)


def _code_hash(booking_id: uuid.UUID, code: str) -> str:
    # The booking id is mixed in, so the same code in two bookings gives two different hashes.
    return hash_code(f"{booking_id}:{code}")


def when_text(moment: datetime, zone: str) -> str:
    local = moment.astimezone(ZoneInfo(zone))
    return local.strftime("%A %d %B %Y, %H:%M") + f" ({zone})"


async def start(
    session: AsyncSession,
    mailer: EmailProvider,
    product: Product,
    name: str,
    email: str,
    starts_at: datetime,
    now: datetime,
) -> Booking:
    s = get_settings()
    starts_at = starts_at.astimezone(UTC)
    if starts_at not in await slots_for(session, product, now):
        raise BookingError("That time is not free any more. Please pick another time.")
    email = email.strip().lower()
    recent = await session.scalar(
        select(func.count(Booking.id)).where(
            Booking.email == email, Booking.created_at > now - timedelta(hours=1)
        )
    )
    if (recent or 0) >= MAX_PENDING_PER_EMAIL:
        raise BookingError("Too many codes for this email. Please try again in an hour.")
    availability = await session.get(Availability, product.id)
    assert availability is not None
    code = f"{secrets.randbelow(1_000_000):06d}"
    booking = Booking(
        id=uuid.uuid4(),
        company_id=product.company_id,
        product_id=product.id,
        name=name,
        email=email,
        starts_at=starts_at,
        ends_at=starts_at + timedelta(minutes=availability.slot_minutes),
        code_expires_at=now + timedelta(minutes=s.booking_code_minutes),
        code_hash="",
    )
    booking.code_hash = _code_hash(booking.id, code)
    session.add(booking)
    await session.commit()
    html, text = code_email(product.name, name, code, s.booking_code_minutes)
    try:
        await mailer.send(Email(email, f"Your {product.name} booking code", html, text))
    except EmailError:
        raise BookingError("The code email could not be sent. Please try again.") from None
    return booking


def _reminders_already_due(booking: Booking, now: datetime) -> None:
    """Booked close to the time: a reminder that is already due is not needed."""
    left = booking.starts_at - now
    booking.reminded_24h = left <= timedelta(hours=24)
    booking.reminded_15m = left <= timedelta(minutes=15)


async def verify(
    session: AsyncSession,
    mailer: EmailProvider,
    settings: Settings,
    product: Product,
    booking_id: uuid.UUID,
    code: str,
    now: datetime,
) -> Confirmed:
    booking = await session.get(Booking, booking_id)
    if booking is None or booking.product_id != product.id or booking.status != "pending":
        raise BookingError("This booking was not found. Please start again.")
    if booking.code_expires_at <= now or booking.code_tries >= MAX_TRIES:
        raise BookingError("The code has expired. Please start again.")
    if not hmac.compare_digest(booking.code_hash, _code_hash(booking.id, code.strip())):
        booking.code_tries += 1
        await session.commit()
        raise BookingError("That code is not right. Check the email and try again.")

    join_code = new_code()
    invite = Invite(
        id=uuid.uuid4(),
        company_id=product.company_id,
        product_id=product.id,
        kind="customer",
        code_hash=hash_code(join_code),
        customer_name=booking.name,
        customer_email=booking.email,
        starts_at=booking.starts_at,
        expires_at=booking.ends_at + timedelta(minutes=settings.booking_open_after_min),
    )
    session.add(invite)
    await session.flush()  # the invite row must exist before the booking points at it
    booking.status, booking.invite_id = "confirmed", invite.id
    _reminders_already_due(booking, now)
    try:
        await session.commit()
    except IntegrityError:  # someone else confirmed the same time a moment earlier
        await session.rollback()
        raise BookingError("Sorry, that time was just taken. Please pick another time.") from None

    url = f"{settings.meet_base_url.rstrip('/')}/join/{join_code}"
    availability = await session.get(Availability, product.id)
    zone = availability.timezone if availability else "UTC"
    await _send_booked(mailer, settings, product, booking, url, zone)
    log.info("booking_confirmed", booking_id=str(booking.id), company_id=str(product.company_id))
    return Confirmed(booking=booking, join_url=url)


async def _send_booked(
    mailer: EmailProvider,
    settings: Settings,
    product: Product,
    booking: Booking,
    url: str,
    zone: str,
) -> None:
    opens = booking.starts_at - timedelta(minutes=settings.booking_open_before_min)
    html, text = booked_email(
        product.name, booking.name, when_text(booking.starts_at, zone), url, when_text(opens, zone)
    )
    ics = calendar_invite(
        uid=str(booking.id),
        start=booking.starts_at,
        end=booking.ends_at,
        title=f"{product.name} onboarding",
        description=f"Join here: {url}",
        url=url,
        organizer=settings.email_from.split("<")[-1].strip("> "),
        attendee=booking.email,
    )
    email = Email(
        booking.email,
        f"Booked: {product.name} onboarding",
        html,
        text,
        [Attachment("invite.ics", ics, "text/calendar")],
    )
    try:
        await mailer.send(email)
    except EmailError:
        log.warning("booking_email_failed", booking_id=str(booking.id))


async def send_due_reminders(
    sessions: async_sessionmaker[AsyncSession], mailer: EmailProvider, now: datetime
) -> int:
    """Send every reminder that is due. Each is sent once: the flag is saved right after."""
    sent = 0
    async with sessions() as session:
        products = (await session.execute(select(Product.id, Product.company_id))).all()
    for product_id, company_id in products:
        async with sessions() as session:
            await set_company(session, company_id)
            product = await session.get(Product, product_id)
            availability = await session.get(Availability, product_id)
            if product is None or availability is None:
                continue
            due = await session.scalars(
                select(Booking).where(
                    Booking.product_id == product_id,
                    Booking.status == "confirmed",
                    Booking.starts_at > now,
                    Booking.starts_at <= now + timedelta(hours=24),
                    (~Booking.reminded_24h) | (~Booking.reminded_15m),
                )
            )
            for booking in due:
                soon = booking.starts_at - now <= timedelta(minutes=15)
                if soon and booking.reminded_15m or not soon and booking.reminded_24h:
                    continue
                html, text = reminder_email(
                    product.name,
                    booking.name,
                    when_text(booking.starts_at, availability.timezone),
                    soon,
                )
                try:
                    await mailer.send(
                        Email(booking.email, f"Reminder: {product.name} onboarding", html, text)
                    )
                except EmailError:
                    log.warning("reminder_failed", booking_id=str(booking.id))
                    continue
                booking.reminded_24h = True  # a 15-minute reminder also covers the 24-hour one
                if soon:
                    booking.reminded_15m = True
                sent += 1
            await session.commit()
    return sent
