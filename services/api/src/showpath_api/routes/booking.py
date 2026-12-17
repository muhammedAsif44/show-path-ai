"""Booking: the public booking page (/book/{slug}), and the admin's hours and booking list."""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.config import Settings, get_settings
from showpath_api.db.session import get_session, set_company
from showpath_api.mailer.provider import EmailProvider, get_email_provider
from showpath_api.models import Availability, Booking, Product
from showpath_api.schemas.booking import (
    AvailabilityBody,
    AvailabilityView,
    BookingDone,
    BookingPage,
    BookingRow,
    BookingStart,
    BookingStarted,
    BookingVerify,
)
from showpath_api.security import EVERYONE, MANAGERS, Db, Member, owned_product, require_role
from showpath_api.services import booking as service

public = APIRouter(prefix="/book", tags=["booking"])
admin = APIRouter(prefix="/products/{product_id}", tags=["booking"])

Session = Annotated[AsyncSession, Depends(get_session)]
Mailer = Annotated[EmailProvider, Depends(get_email_provider)]
Config = Annotated[Settings, Depends(get_settings)]
Reader = Annotated[Member, Depends(require_role(*EVERYONE))]
Manager = Annotated[Member, Depends(require_role(*MANAGERS))]


async def _product(session: AsyncSession, slug: str) -> Product:
    product = await session.scalar(select(Product).where(Product.slug == slug.strip().lower()))
    if product is None or not product.is_live:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Booking page not found")
    await set_company(session, product.company_id)
    return product


@public.get("/{slug}")
async def booking_page(slug: str, session: Session) -> BookingPage:
    product = await _product(session, slug)
    availability = await session.get(Availability, product.id)
    if availability is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Booking page not found")
    return BookingPage(
        product_name=product.name,
        timezone=availability.timezone,
        slot_minutes=availability.slot_minutes,
        slots=await service.slots_for(session, product, datetime.now(UTC)),
    )


@public.post("/{slug}/start", status_code=status.HTTP_201_CREATED)
async def start_booking(
    slug: str, body: BookingStart, session: Session, mailer: Mailer
) -> BookingStarted:
    product = await _product(session, slug)
    try:
        booking = await service.start(
            session, mailer, product, body.name, str(body.email), body.starts_at, datetime.now(UTC)
        )
    except service.BookingError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from None
    return BookingStarted(booking_id=booking.id)


@public.post("/{slug}/verify")
async def verify_booking(
    slug: str, body: BookingVerify, session: Session, mailer: Mailer, settings: Config
) -> BookingDone:
    product = await _product(session, slug)
    try:
        done = await service.verify(
            session, mailer, settings, product, body.booking_id, body.code, datetime.now(UTC)
        )
    except service.BookingError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from None
    return BookingDone(
        starts_at=done.booking.starts_at, ends_at=done.booking.ends_at, join_url=done.join_url
    )


def _view(body: AvailabilityBody, product: Product, settings: Settings) -> AvailabilityView:
    url = f"{settings.meet_base_url.rstrip('/')}/book/{product.slug}"
    return AvailabilityView(**body.model_dump(), book_url=url)


@admin.get("/availability")
async def get_availability(
    product_id: uuid.UUID, member: Reader, session: Db, settings: Config
) -> AvailabilityView:
    product = await owned_product(session, product_id, member)
    row = await session.get(Availability, product_id)
    if row is None:
        return _view(AvailabilityBody(), product, settings)
    body = AvailabilityBody.model_validate(
        {"timezone": row.timezone, "slot_minutes": row.slot_minutes, "weekly": row.weekly}
    )
    return _view(body, product, settings)


@admin.put("/availability")
async def save_availability(
    product_id: uuid.UUID, body: AvailabilityBody, member: Manager, session: Db, settings: Config
) -> AvailabilityView:
    product = await owned_product(session, product_id, member)
    row = await session.get(Availability, product_id)
    if row is None:
        row = Availability(product_id=product.id, company_id=product.company_id)
        session.add(row)
    row.timezone, row.slot_minutes = body.timezone, body.slot_minutes
    row.weekly = {day: [list(r) for r in ranges] for day, ranges in body.weekly.items()}
    await session.commit()
    return _view(body, product, settings)


@admin.get("/bookings")
async def list_bookings(product_id: uuid.UUID, member: Reader, session: Db) -> list[BookingRow]:
    await owned_product(session, product_id, member)
    rows = await session.scalars(
        select(Booking)
        .where(
            Booking.product_id == product_id,
            Booking.status == "confirmed",
            Booking.ends_at >= datetime.now(UTC),
        )
        .order_by(Booking.starts_at)
        .limit(100)
    )
    return [BookingRow.model_validate(b, from_attributes=True) for b in rows]
