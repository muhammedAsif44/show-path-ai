"""Sign in, sign out, "who am I", and accepting a team invite."""

import asyncio
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, select

from showpath_api.logging import get_logger
from showpath_api.models import Company, Membership, TeamInvite, User, UserSession
from showpath_api.schemas.admin import AcceptInviteBody, AuthConfig, GoogleBody, LoginBody, MeOut
from showpath_api.security import COOKIE_NAME, CSRF_HEADER, Config, Db, Member, current_member
from showpath_api.services import auth

router = APIRouter(prefix="/auth", tags=["auth"])
log = get_logger()

WRONG = "Wrong email or password"


def _need_header(request: Request) -> None:
    if not request.headers.get(CSRF_HEADER):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Missing X-Requested-With header")


async def _me(session: Db, email: str, name: str, role: str, company_id: uuid.UUID) -> MeOut:
    company = await session.get(Company, company_id)
    assert company is not None
    return MeOut.model_validate(
        {"email": email, "name": name, "role": role, "company_name": company.name}
    )


async def _sign_in(
    session: Db,
    settings: Config,
    response: Response,
    user: User,
    company_id: uuid.UUID | None = None,
) -> MeOut:
    try:
        token, company_id = await auth.start_session(
            session, user.id, settings.session_days, company_id
        )
    except auth.SignInError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, WRONG) from None
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=settings.session_days * 86400,
        httponly=True,  # JavaScript cannot read it
        secure=settings.env != "development",  # https only outside your laptop
        samesite="lax",
    )
    membership = await session.get(Membership, (user.id, company_id))
    assert membership is not None
    log.info("signed_in", user_id=str(user.id), company_id=str(company_id))
    return await _me(session, user.email, user.name, membership.role, company_id)


@router.get("/config")
async def config(settings: Config) -> AuthConfig:
    return AuthConfig(google_client_id=settings.google_client_id)


@router.post("/login", dependencies=[Depends(_need_header)])
async def login(body: LoginBody, session: Db, settings: Config, response: Response) -> MeOut:
    try:
        user = await auth.check_password(session, str(body.email), body.password)
    except auth.TooManyAttemptsError:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "Too many tries. Wait 15 minutes."
        ) from None
    except auth.SignInError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, WRONG) from None
    return await _sign_in(session, settings, response, user)


@router.post("/google", dependencies=[Depends(_need_header)])
async def google(body: GoogleBody, session: Db, settings: Config, response: Response) -> MeOut:
    """Only people already on a team can sign in with Google."""
    if not settings.google_client_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Google sign-in is not set up")
    try:
        email = await asyncio.to_thread(
            auth.verify_google_token, body.credential, settings.google_client_id
        )
    except auth.SignInError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Google sign-in failed") from None
    user = await session.scalar(select(User).where(User.email == email))
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "This Google account is not on a team")
    return await _sign_in(session, settings, response, user)


@router.post("/accept-invite", dependencies=[Depends(_need_header)])
async def accept_invite(
    body: AcceptInviteBody, session: Db, settings: Config, response: Response
) -> MeOut:
    invite = await session.scalar(
        select(TeamInvite)
        .where(TeamInvite.code_hash == auth.hash_token(body.code))
        .with_for_update()
    )
    if invite is None or invite.accepted_at or invite.expires_at <= datetime.now(UTC):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This invite link does not work any more")
    email, role, company_id = invite.email, invite.role, invite.company_id
    user = await session.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(
            email=email,
            name=body.name,
            password_hash=await asyncio.to_thread(auth.hash_password, body.password),
        )
        session.add(user)
        await session.flush()
    else:
        # An existing account: the link alone must not be enough to take it over.
        try:
            await auth.check_password(session, email, body.password)
        except (auth.SignInError, auth.TooManyAttemptsError):
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED, "Enter your existing password"
            ) from None
    if await session.get(Membership, (user.id, company_id)) is None:
        session.add(Membership(user_id=user.id, company_id=company_id, role=role))
    invite.accepted_at = datetime.now(UTC)
    # Sign out old sessions, so the new company is the active one.
    await session.execute(delete(UserSession).where(UserSession.user_id == user.id))
    await session.commit()
    return await _sign_in(session, settings, response, user, company_id)


@router.get("/me")
async def me(member: Annotated[Member, Depends(current_member)], session: Db) -> MeOut:
    assert member.company_id is not None
    return await _me(session, member.email, member.name, member.role, member.company_id)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    response: Response,
    session: Db,
    member: Annotated[Member, Depends(current_member)],
) -> None:
    token = request.cookies.get(COOKIE_NAME, "")
    await session.execute(
        delete(UserSession).where(UserSession.token_hash == auth.hash_token(token))
    )
    await session.commit()
    response.delete_cookie(COOKIE_NAME)
