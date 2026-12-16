"""Passwords, sessions and Google sign-in. No HTTP code in here."""

import asyncio
import hashlib
import secrets
import time
import uuid
from collections import defaultdict
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.models import Membership, User, UserSession

_hasher = PasswordHasher()  # argon2id with the library's recommended settings
# Checked when the email is unknown, so both answers take about the same time.
_DUMMY_HASH = _hasher.hash("not a real password")

MAX_FAILURES, WINDOW_SECONDS = 5, 15 * 60
_failures: dict[str, list[float]] = defaultdict(list)


class SignInError(Exception):
    """Wrong email or password, or no team membership. Deliberately gives no detail."""


class TooManyAttemptsError(Exception):
    pass


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def password_matches(password: str, password_hash: str | None) -> bool:
    try:
        _hasher.verify(password_hash or _DUMMY_HASH, password)
    except (Argon2Error, InvalidHashError):
        return False
    return password_hash is not None


async def check_password(session: AsyncSession, email: str, password: str) -> User:
    """The user for this email and password. Blocks guessing (kept in this process's memory)."""
    email = email.strip().lower()
    cutoff = time.monotonic() - WINDOW_SECONDS
    _failures[email] = [t for t in _failures[email] if t > cutoff]
    if len(_failures[email]) >= MAX_FAILURES:
        raise TooManyAttemptsError
    user = await session.scalar(select(User).where(User.email == email))
    stored = user.password_hash if user else None
    ok = await asyncio.to_thread(password_matches, password, stored)
    if not ok or user is None:
        _failures[email].append(time.monotonic())
        raise SignInError
    _failures.pop(email, None)
    return user


async def start_session(
    session: AsyncSession, user_id: uuid.UUID, days: int, company_id: uuid.UUID | None = None
) -> tuple[str, uuid.UUID]:
    """A new signed-in session. Returns the secret for the cookie, and the company."""
    if company_id is None:
        company_id = await session.scalar(
            select(Membership.company_id).where(Membership.user_id == user_id).limit(1)
        )
    if company_id is None:
        raise SignInError
    token = new_token()
    await session.execute(delete(UserSession).where(UserSession.expires_at <= datetime.now(UTC)))
    session.add(
        UserSession(
            token_hash=hash_token(token),
            user_id=user_id,
            company_id=company_id,
            expires_at=datetime.now(UTC) + timedelta(days=days),
        )
    )
    await session.commit()
    return token, company_id


def verify_google_token(credential: str, client_id: str) -> str:
    """The verified email inside a Google ID token. Blocking: run it in a thread."""
    from google.auth.transport import requests
    from google.oauth2 import id_token

    try:
        claims = id_token.verify_oauth2_token(credential, requests.Request(), client_id)  # type: ignore[no-untyped-call]
    except ValueError:
        raise SignInError from None
    if not claims.get("email_verified") or not claims.get("email"):
        raise SignInError
    return str(claims["email"]).lower()
