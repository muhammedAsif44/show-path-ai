import json

from showpath_agent.messaging import PROTOCOL_TOPIC, build_status
from showpath_agent.publisher import Publisher


class FakeParticipant:
    def __init__(self, fail: bool = False) -> None:
        self.sent: list[tuple[bytes | str, bool, str]] = []
        self.fail = fail

    async def publish_data(
        self, payload: bytes | str, *, reliable: bool = True, topic: str = ""
    ) -> None:
        if self.fail:
            raise ConnectionError("room closed")
        self.sent.append((payload, reliable, topic))


async def test_sends_reliable_json_on_our_topic() -> None:
    participant = FakeParticipant()
    assert await Publisher(participant).send(build_status("thinking")) is True
    payload, reliable, topic = participant.sent[0]
    assert reliable is True and topic == PROTOCOL_TOPIC
    assert json.loads(payload)["state"] == "thinking"


async def test_a_failed_send_does_not_raise() -> None:
    assert await Publisher(FakeParticipant(fail=True)).send(build_status("idle")) is False
