"""The talking face. One interface, two providers (Simli, Anam), and a safe fall-back to voice.

How it works: the avatar service joins the room as its own participant. The agent sends the AI's
voice to it instead of to the room; the service makes a moving face that matches the sound and
publishes video and audio. If anything goes wrong we point the voice back at the room.
"""

import logging
import os
from collections.abc import Callable
from typing import Any, Protocol

from livekit import rtc
from livekit.agents import AgentSession

# LiveKit plugins must be imported when the worker starts, not inside a meeting.
from livekit.plugins import anam, simli

log = logging.getLogger("showpath_agent")

JOIN_TIMEOUT_S = 20.0


class AvatarProvider(Protocol):
    """What LiveKit's avatar plugins already offer."""

    @property
    def avatar_identity(self) -> str: ...

    async def start(self, agent_session: Any, room: rtc.Room) -> None: ...

    async def wait_for_join(self, *, timeout: float | None = 30.0) -> None: ...

    async def aclose(self) -> None: ...


def build_simli(avatar_id: str) -> AvatarProvider:
    key = os.getenv("SIMLI_API_KEY", "")
    if not key:
        raise ValueError("SIMLI_API_KEY is not set")
    provider: AvatarProvider = simli.AvatarSession(
        simli_config=simli.SimliConfig(api_key=key, face_id=avatar_id)
    )
    return provider


def build_anam(avatar_id: str) -> AvatarProvider:
    if not os.getenv("ANAM_API_KEY"):
        raise ValueError("ANAM_API_KEY is not set")
    provider: AvatarProvider = anam.AvatarSession(
        persona_config=anam.PersonaConfig(name="Presenter", avatarId=avatar_id)
    )
    return provider


AVATAR_BUILDERS: dict[str, Callable[[str], AvatarProvider]] = {
    "simli": build_simli,
    "anam": build_anam,
}


def _tail(session: AgentSession[Any]) -> Any:
    """The last link of the audio output: where the voice really goes."""
    sink = session.output.audio
    while sink is not None and sink.next_in_chain is not None:
        sink = sink.next_in_chain
    return sink


class Face:
    """Starts the avatar and can drop it at any moment. The meeting never stops because of it."""

    def __init__(
        self,
        session: AgentSession[Any],
        on_started: Callable[[], None],
        on_stopped: Callable[[], None],
    ) -> None:
        self._session = session
        self._on_started, self._on_stopped = on_started, on_stopped
        self._avatar: AvatarProvider | None = None
        self._voice: Any = None
        self.blocked = False  # poor internet: do not use a face

    @property
    def identity(self) -> str | None:
        return self._avatar.avatar_identity if self._avatar else None

    async def start(self, name: str, avatar_id: str, room: rtc.Room) -> bool:
        if name == "none" or self.blocked:
            return False
        self._voice = _tail(self._session)
        try:
            self._avatar = AVATAR_BUILDERS[name](avatar_id)
            await self._avatar.start(self._session, room)
            await self._avatar.wait_for_join(timeout=JOIN_TIMEOUT_S)
            # Some plugins only log a failure and return: check that the voice was moved.
            if _tail(self._session) is self._voice or self.blocked:
                raise RuntimeError("the avatar did not start")
        except Exception as error:
            log.warning("avatar %s failed, voice only: %s: %s", name, type(error).__name__, error)
            await self.stop()
            return False
        self._on_started()
        return True

    async def stop(self) -> None:
        """Back to voice only. Safe to call more than once."""
        avatar, self._avatar = self._avatar, None
        if avatar is None:
            return
        if self._voice is not None and _tail(self._session) is not self._voice:
            self._session.output.replace_audio_tail(self._voice)
        self._on_stopped()
        try:
            await avatar.aclose()
        except Exception as error:
            log.warning("closing the avatar failed: %s", type(error).__name__)
