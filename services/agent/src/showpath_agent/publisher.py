"""Sends protocol messages into the LiveKit room. A thin wrapper, so the rest of the code
does not depend on LiveKit's data API."""

import logging
from typing import Protocol

from showpath_protocol import AnyMessage

from showpath_agent.messaging import PROTOCOL_TOPIC, encode

log = logging.getLogger("showpath_agent")


class _LocalParticipant(Protocol):
    async def publish_data(
        self, payload: bytes | str, *, reliable: bool = True, topic: str = ""
    ) -> None: ...


class Publisher:
    def __init__(self, local_participant: _LocalParticipant) -> None:
        self._participant = local_participant

    async def send(self, message: AnyMessage) -> bool:
        """Send one message. Never raises: a lost caption must not stop the conversation."""
        try:
            await self._participant.publish_data(
                encode(message), reliable=True, topic=PROTOCOL_TOPIC
            )
            return True
        except Exception as error:  # network or size problems: log and continue
            log.warning("could not send %s message: %s", message.type, type(error).__name__)
            return False
