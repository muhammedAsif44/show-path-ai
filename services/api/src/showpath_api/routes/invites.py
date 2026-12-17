"""Invites: staff create personal join links, the join page looks a code up."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.config import Settings, get_settings
from showpath_api.db.session import get_session, set_company
from showpath_api.models import PresenterSettings, Product
from showpath_api.schemas.invites import InviteCreate, InviteCreated, InviteInfo, InviteLookup
from showpath_api.security import require_admin_key
from showpath_api.services import invites as invites_service
from showpath_api.services.invites import InviteInvalidError
from showpath_api.services.progress import UnknownRoleError, role_options

router = APIRouter(prefix="/invites", tags=["invites"])

Session = Annotated[AsyncSession, Depends(get_session)]
Config = Annotated[Settings, Depends(get_settings)]


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin_key)])
async def create_invite(body: InviteCreate, session: Session, settings: Config) -> InviteCreated:
    """Staff only. The code and link are returned once and cannot be shown again."""
    try:
        return await invites_service.create_invite(session, settings, body)
    except invites_service.NotLiveError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from None
    except UnknownRoleError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown role") from None
    except invites_service.ProductNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found") from None


@router.post("/lookup")
async def lookup_invite(body: InviteLookup, session: Session) -> InviteInfo:
    """The join page calls this with the code from the link, to prefill the form.

    POST with the code in the body (not GET with the code in the URL), so the code is never
    written into access logs.
    """
    try:
        invite = await invites_service.find_valid_invite(session, body.code, check_open=False)
    except InviteInvalidError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invite not found or expired") from None
    product = (
        await session.execute(select(Product).where(Product.id == invite.product_id))
    ).scalar_one()
    await set_company(session, invite.company_id)
    presenter = await session.get(PresenterSettings, invite.product_id)
    return InviteInfo.model_validate(
        {
            "product_name": product.name,
            "product_slug": product.slug,
            "customer_name": invite.customer_name,
            "role": invite.role,
            "language": invite.language,
            "needs_role": invite.role is None,
            "roles": [
                {"key": k, "name": n} for k, n in await role_options(session, invite.product_id)
            ],
            "mode": invite.kind,
            "presenter_name": presenter.name if presenter else "Maya",
            "expires_at": invite.expires_at,
            "opens_at": invites_service.opens_at(invite),
        }
    )
