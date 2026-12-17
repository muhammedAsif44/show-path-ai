"""LiveKit: join tokens and agent dispatch.

Everything LiveKit-related sits behind the small `LiveKitGateway` interface, so the rest of
the code (and the tests) never depend on LiveKit directly. Tests plug in a fake gateway.

SDK names used here were checked against livekit-api 2.0.1 and the LiveKit docs:
- api.AccessToken(key, secret) with .with_identity(), .with_name(), .with_ttl(),
  .with_grants(api.VideoGrants(...)) and .to_jwt()
- .with_attributes({...}) (participant attributes the agent can read; livekit-api 2.0.1)
- api.LiveKitAPI(url, key, secret).agent_dispatch.create_dispatch(
      api.CreateAgentDispatchRequest(...))
"""

import datetime
import json
from typing import Annotated, Any, Protocol

from fastapi import Depends
from livekit import api

from showpath_api.config import Settings, get_settings

# The agent reads this participant attribute to know a team member (not the customer) joined.
STAFF_ATTRIBUTE = "showpath.role"


class LiveKitError(Exception):
    """LiveKit could not do what we asked (not configured, or the call failed)."""


class LiveKitGateway(Protocol):
    def create_join_token(self, *, identity: str, name: str, room_name: str) -> str:
        """A signed pass that lets ONE person join ONE room."""
        ...

    def create_staff_token(self, *, identity: str, name: str, room_name: str) -> str:
        """A short pass for a team member to join a customer's room (attribute showpath.role)."""
        ...

    async def dispatch_agent(self, *, room_name: str, metadata: dict[str, Any]) -> None:
        """Ask LiveKit to send our AI agent into the room."""
        ...

    @property
    def url(self) -> str:
        """The LiveKit address the browser connects to (wss://...)."""
        ...


class RealLiveKitGateway:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    @property
    def url(self) -> str:
        return self._settings.livekit_url

    def _credentials(self) -> tuple[str, str]:
        key = self._settings.livekit_api_key.get_secret_value()
        secret = self._settings.livekit_api_secret.get_secret_value()
        if not key or not secret:
            raise LiveKitError("LiveKit API key and secret are not configured")
        return key, secret

    def create_join_token(self, *, identity: str, name: str, room_name: str) -> str:
        key, secret = self._credentials()
        grants = api.VideoGrants(
            room_join=True,
            room=room_name,  # the token only works for this one room
            can_publish=True,
            can_subscribe=True,
            can_publish_data=True,
            can_publish_sources=["camera", "microphone", "screen_share", "screen_share_audio"],
        )
        return (
            api.AccessToken(key, secret)
            .with_identity(identity)
            .with_name(name)
            .with_ttl(datetime.timedelta(minutes=self._settings.livekit_token_ttl_minutes))
            .with_grants(grants)
            .to_jwt()
        )

    def create_staff_token(self, *, identity: str, name: str, room_name: str) -> str:
        key, secret = self._credentials()
        grants = api.VideoGrants(
            room_join=True,
            room=room_name,
            can_publish=True,
            can_subscribe=True,
            can_publish_data=True,
            # Staff talk and may show their camera; they never share a screen into the meeting.
            can_publish_sources=["camera", "microphone"],
        )
        return (
            api.AccessToken(key, secret)
            .with_identity(identity)
            .with_name(name)
            .with_attributes({STAFF_ATTRIBUTE: "staff"})
            .with_ttl(datetime.timedelta(minutes=self._settings.staff_token_ttl_minutes))
            .with_grants(grants)
            .to_jwt()
        )

    async def dispatch_agent(self, *, room_name: str, metadata: dict[str, Any]) -> None:
        key, secret = self._credentials()
        request = api.CreateAgentDispatchRequest(
            agent_name=self._settings.livekit_agent_name,
            room=room_name,
            metadata=json.dumps(metadata),
        )
        try:
            async with api.LiveKitAPI(self._settings.livekit_url, key, secret) as lkapi:
                await lkapi.agent_dispatch.create_dispatch(request)
        except Exception as error:  # the SDK raises several error types (network, auth, twirp)
            raise LiveKitError(f"agent dispatch failed: {type(error).__name__}") from error


def get_livekit_gateway(settings: Annotated[Settings, Depends(get_settings)]) -> LiveKitGateway:
    """FastAPI dependency. Tests override this with a fake."""
    return RealLiveKitGateway(settings)
