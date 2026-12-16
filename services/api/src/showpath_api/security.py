"""Small access checks shared by routes.

Staff sign in once and get a random id in an HttpOnly cookie. On every request we look the
session up, read the person's role in that company, and allow or block the action.
"""

import secrets
import uuid
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.config import Settings, get_settings
from showpath_api.db.session import get_session, set_company
from showpath_api.models import Membership, Product, User, UserSession
from showpath_api.services.auth import hash_token

Config = Annotated[Settings, Depends(get_settings)]
Db = Annotated[AsyncSession, Depends(get_session)]

COOKIE_NAME = "showpath_session"
# A header other websites cannot add without permission (CORS), so they cannot act for you.
CSRF_HEADER = "X-Requested-With"

EVERYONE = ("owner", "admin", "editor", "support")
KNOWLEDGE_WRITERS = ("owner", "admin", "editor")
MANAGERS = ("owner", "admin")
MEETING_VIEWERS = ("owner", "admin", "support")


@dataclass(frozen=True)
class Member:
    user_id: uuid.UUID | None  # None only for the staff key
    company_id: uuid.UUID | None  # None only for the staff key (any company)
    role: str
    email: str = ""
    name: str = ""


def require_admin_key(
    settings: Config, x_admin_key: Annotated[str | None, Header()] = None
) -> None:
    """Staff key for scripts. If no ADMIN_KEY is configured, every call is refused."""
    expected = settings.admin_key.get_secret_value()
    if not expected or not x_admin_key or not secrets.compare_digest(x_admin_key, expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not allowed")


async def current_member(request: Request, session: Db) -> Member:
    token = request.cookies.get(COOKIE_NAME)
    row = None
    if token:
        row = (
            await session.execute(
                select(User, Membership)
                .select_from(UserSession)
                .join(User, User.id == UserSession.user_id)
                .join(
                    Membership,
                    (Membership.user_id == UserSession.user_id)
                    & (Membership.company_id == UserSession.company_id),
                )
                .where(
                    UserSession.token_hash == hash_token(token),
                    UserSession.expires_at > datetime.now(UTC),
                )
            )
        ).first()
    if row is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please sign in")
    if request.method not in ("GET", "HEAD", "OPTIONS") and not request.headers.get(CSRF_HEADER):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Missing X-Requested-With header")
    user, membership = row
    return Member(user.id, membership.company_id, membership.role, user.email, user.name)


def _check_role(member: Member, roles: tuple[str, ...]) -> Member:
    if member.role not in roles:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your role does not allow this")
    return member


def require_role(*roles: str) -> Callable[..., Coroutine[Any, Any, Member]]:
    async def check(member: Annotated[Member, Depends(current_member)]) -> Member:
        return _check_role(member, roles)

    return check


def require_role_or_staff_key(*roles: str) -> Callable[..., Coroutine[Any, Any, Member]]:
    """Like require_role, but scripts may still use X-Admin-Key (documents)."""

    async def check(
        request: Request,
        session: Db,
        settings: Config,
        x_admin_key: Annotated[str | None, Header()] = None,
    ) -> Member:
        if x_admin_key is not None:
            require_admin_key(settings, x_admin_key)
            return Member(None, None, "owner")
        return _check_role(await current_member(request, session), roles)

    return check


async def owned_product(session: AsyncSession, product_id: uuid.UUID, member: Member) -> Product:
    """The product, only if it belongs to the member's company. Also sets Row-Level Security.

    "Not found" for another company's product, so ids cannot be probed.
    """
    product = await session.get(Product, product_id)
    if product is None or member.company_id not in (None, product.company_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    await set_company(session, product.company_id)
    return product


def require_internal_token(
    settings: Config, authorization: Annotated[str | None, Header()] = None
) -> None:
    """For /internal endpoints used by the AI agent: "Authorization: Bearer <token>".

    If no INTERNAL_TOKEN is configured, the endpoints are off.
    """
    expected = settings.internal_token.get_secret_value()
    scheme, _, token = (authorization or "").partition(" ")
    if (
        not expected
        or scheme.lower() != "bearer"
        or not secrets.compare_digest(token.strip(), expected)
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not allowed")
