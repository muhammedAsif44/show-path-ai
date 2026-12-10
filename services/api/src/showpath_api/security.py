"""Small access checks shared by routes."""

import secrets
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status

from showpath_api.config import Settings, get_settings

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
