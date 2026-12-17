"""Create invites and check invite codes. No HTTP code in here."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.config import Settings, get_settings
from showpath_api.db.session import set_company
from showpath_api.logging import get_logger
from showpath_api.models import Invite, Product
from showpath_api.schemas.invites import InviteCreate, InviteCreated
from showpath_api.services.progress import check_role

log = get_logger()


class ProductNotFoundError(Exception):
    pass


class NotLiveError(Exception):
    """The product has not passed its test and gone live yet."""


NOT_LIVE = "This product is not live yet. Run 'Test the AI' and press Go live first."


class InviteInvalidError(Exception):
    """Unknown, expired or malformed code. Deliberately gives no reason."""


def hash_code(code: str) -> str:
    """SHA-256 is enough: the code is 256 random bits, so it cannot be guessed."""
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def new_code() -> str:
    return secrets.token_urlsafe(32)  # 43 characters, from the OS secure random source


async def create_invite(
    session: AsyncSession, settings: Settings, data: InviteCreate, kind: str = "customer"
) -> InviteCreated:
    product = await session.scalar(select(Product).where(Product.slug == data.product_slug))
    if product is None:
        raise ProductNotFoundError(data.product_slug)
    if kind == "customer" and not product.is_live:
        raise NotLiveError(NOT_LIVE)
    await set_company(session, product.company_id)
    await check_role(session, product.id, data.role)

    code = new_code()
    days = data.expires_in_days or settings.invite_default_days
    invite = Invite(
        company_id=product.company_id,
        product_id=product.id,
        kind=kind,
        code_hash=hash_code(code),
        customer_name=data.customer_name,
        customer_email=str(data.customer_email),
        role=data.role,
        language=data.language,
        expires_at=datetime.now(UTC) + timedelta(days=days),
    )
    session.add(invite)
    await session.commit()
    log.info("invite_created", invite_id=str(invite.id), company_id=str(product.company_id))
    return InviteCreated(
        invite_id=invite.id,
        code=code,
        join_url=f"{settings.meet_base_url.rstrip('/')}/join/{code}",
        expires_at=invite.expires_at,
    )


class InviteNotOpenError(Exception):
    """A booked meeting's link used too early. Carries the time it opens."""

    def __init__(self, opens_at: datetime) -> None:
        super().__init__(opens_at.isoformat())
        self.opens_at = opens_at


def opens_at(invite: Invite) -> datetime | None:
    """When a booked meeting's link starts to work (None = it works now)."""
    if invite.starts_at is None:
        return None
    opening = invite.starts_at - timedelta(minutes=get_settings().booking_open_before_min)
    return opening if datetime.now(UTC) < opening else None


async def find_valid_invite(session: AsyncSession, code: str, check_open: bool = True) -> Invite:
    """The invite for a code. Booked links only work from shortly before the booked time until
    shortly after it (expires_at); otherwise InviteNotOpenError / InviteInvalidError."""
    invite = await session.scalar(select(Invite).where(Invite.code_hash == hash_code(code)))
    if invite is None or invite.expires_at <= datetime.now(UTC):
        raise InviteInvalidError
    opening = opens_at(invite)
    if check_open and opening is not None:
        raise InviteNotOpenError(opening)
    return invite
