"""Team: see members, invite people, change roles. Owners and admins only."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select

from showpath_api.logging import get_logger
from showpath_api.models import Membership, TeamInvite, User
from showpath_api.schemas.admin import MemberOut, RoleBody, TeamInviteBody, TeamInviteOut
from showpath_api.security import MANAGERS, Config, Db, Member, require_role
from showpath_api.services import auth

router = APIRouter(prefix="/team", tags=["team"])
log = get_logger()

Manager = Annotated[Member, Depends(require_role(*MANAGERS))]
INVITE_DAYS = 7


def _only_owner_touches_owner(member: Member, *roles: str) -> None:
    if "owner" in roles and member.role != "owner":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only an owner can do this")


@router.get("")
async def list_members(member: Manager, session: Db) -> list[MemberOut]:
    rows = await session.execute(
        select(User, Membership.role)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.company_id == member.company_id)
        .order_by(User.email)
    )
    return [
        MemberOut.model_validate({"user_id": u.id, "email": u.email, "name": u.name, "role": role})
        for u, role in rows
    ]


@router.post("/invites", status_code=status.HTTP_201_CREATED)
async def invite(
    body: TeamInviteBody, member: Manager, session: Db, settings: Config
) -> TeamInviteOut:
    """We do not send email yet: copy the link and send it yourself. It works once."""
    _only_owner_touches_owner(member, body.role)
    assert member.company_id is not None
    code = auth.new_token()
    expires = datetime.now(UTC) + timedelta(days=INVITE_DAYS)
    session.add(
        TeamInvite(
            company_id=member.company_id,
            email=str(body.email).lower(),
            role=body.role,
            code_hash=auth.hash_token(code),
            expires_at=expires,
        )
    )
    await session.commit()
    log.info("team_invite_created", company_id=str(member.company_id), role=body.role)
    # The code is after "#", so browsers never send it to a server's access log.
    link = f"{settings.admin_base_url.rstrip('/')}/accept-invite#{code}"
    return TeamInviteOut(link=link, expires_at=expires)


@router.patch("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def change_role(user_id: uuid.UUID, body: RoleBody, member: Manager, session: Db) -> None:
    target = await session.get(Membership, (user_id, member.company_id))
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Person not found")
    _only_owner_touches_owner(member, body.role, target.role)
    if target.role == "owner" and body.role != "owner":
        owners = await session.scalar(
            select(func.count())
            .select_from(Membership)
            .where(Membership.company_id == member.company_id, Membership.role == "owner")
        )
        if owners == 1:
            raise HTTPException(status.HTTP_409_CONFLICT, "A company needs at least one owner")
    target.role = body.role
    await session.commit()
