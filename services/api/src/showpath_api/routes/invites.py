"""Invites: staff create personal join links, the join page looks a code up."""

import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.config import Settings, get_settings
from showpath_api.db.session import get_session
from showpath_api.models import Product
from showpath_api.schemas.invites import InviteCreate, InviteCreated, InviteInfo, InviteLookup
from showpath_api.services import invites as invites_service
from showpath_api.services.invites import InviteInvalidError

router = APIRouter(prefix="/invites", tags=["invites"])

Session = Annotated[AsyncSession, Depends(get_session)]
Config = Annotated[Settings, Depends(get_settings)]


def require_admin_key(
    settings: Config, x_admin_key: Annotated[str | None, Header()] = None
) -> None:
    """Temporary staff check until real login exists (Phase 4).

    If no ADMIN_KEY is configured, the endpoint is off: every call is refused.
    """
    expected = settings.admin_key.get_secret_value()
    if not expected or not x_admin_key or not secrets.compare_digest(x_admin_key, expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not allowed")


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin_key)])
async def create_invite(body: InviteCreate, session: Session, settings: Config) -> InviteCreated:
    """Staff only. The code and link are returned once and cannot be shown again."""
    try:
        return await invites_service.create_invite(session, settings, body)
    except invites_service.ProductNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found") from None


@router.post("/lookup")
async def lookup_invite(body: InviteLookup, session: Session) -> InviteInfo:
    """The join page calls this with the code from the link, to prefill the form.

    POST with the code in the body (not GET with the code in the URL), so the code is never
    written into access logs.
    """
    try:
        invite = await invites_service.find_valid_invite(session, body.code)
    except InviteInvalidError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invite not found or expired") from None
    product = (
        await session.execute(select(Product).where(Product.id == invite.product_id))
    ).scalar_one()
    return InviteInfo.model_validate(
        {
            "product_name": product.name,
            "product_slug": product.slug,
            "customer_name": invite.customer_name,
            "role": invite.role,
            "language": invite.language,
            "needs_role": invite.role is None,
            "expires_at": invite.expires_at,
        }
    )
