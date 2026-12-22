import json
import uuid

import pytest
from showpath_protocol import CaptionMessage, StatusMessage

from showpath_agent.messaging import (
    MAX_PACKET_BYTES,
    PROTOCOL_TOPIC,
    accept_from_browser,
    build_caption,
    build_status,
    encode,
    status_for,
)


def chat_packet(text: str = "How do I create an invoice?", **over: object) -> bytes:
    body = {"v": 1, "id": str(uuid.uuid4()), "ts": 1765270000000, "type": "chat", "text": text}
    body.update(over)
    return json.dumps(body).encode()


@pytest.mark.parametrize(
    ("agent_state", "status"),
    [
        ("thinking", "thinking"),
        ("speaking", "speaking"),
        ("listening", "idle"),
        ("idle", "idle"),
        ("initializing", "idle"),
        ("dancing", None),
    ],
)
def test_agent_states_map_to_browser_status(agent_state: str, status: str | None) -> None:
    assert status_for(agent_state) == status


def test_status_and_caption_are_valid_protocol_messages() -> None:
    status = build_status("thinking")
    assert isinstance(status, StatusMessage) and status.state == "thinking" and status.v == 1
    caption = build_caption("Click Sales on the left.", "en", final=True)
    assert isinstance(caption, CaptionMessage) and caption.final is True
    assert build_status("idle").id != build_status("idle").id  # every message has its own id


def test_encode_gives_json_that_leaves_out_unset_fields() -> None:
    data = json.loads(encode(build_status("speaking")))
    assert data["type"] == "status" and data["state"] == "speaking"


def test_encode_refuses_messages_bigger_than_a_packet() -> None:
    with pytest.raises(ValueError):
        encode(build_caption("x" * (MAX_PACKET_BYTES + 10), "en", final=True))


def test_accepts_a_chat_from_the_customer() -> None:
    message = accept_from_browser(chat_packet(), PROTOCOL_TOPIC, from_customer=True)
    assert message is not None and message.type == "chat"


@pytest.mark.parametrize(
    ("data", "topic", "from_customer"),
    [
        (chat_packet(), "other-topic", True),  # not our topic
        (chat_packet(), None, True),
        (chat_packet(), PROTOCOL_TOPIC, False),  # sent by another agent, not the customer
        (b"not json", PROTOCOL_TOPIC, True),
        (chat_packet(text=""), PROTOCOL_TOPIC, True),  # invalid: empty text
        (chat_packet(secret="x"), PROTOCOL_TOPIC, True),  # unknown field
        (
            json.dumps(
                {"v": 1, "id": str(uuid.uuid4()), "ts": 1, "type": "status", "state": "idle"}
            ).encode(),
            PROTOCOL_TOPIC,
            True,
        ),  # the browser may not send agent messages
    ],
)
def test_ignores_everything_else(data: bytes, topic: str | None, from_customer: bool) -> None:
    assert accept_from_browser(data, topic, from_customer) is None


def test_markdown_is_removed_from_captions() -> None:
    from showpath_agent.messaging import strip_markdown

    assert strip_markdown("Click **Cancel Booking** now.") == "Click Cancel Booking now."
    assert strip_markdown("Open `Money`, then *Cash book*.") == "Open Money, then Cash book."
    assert strip_markdown("## Steps\n- First\n- Second") == "Steps\nFirst\nSecond"
    assert strip_markdown("See [the guide](https://x.y/z).") == "See the guide."
    assert strip_markdown("Plain sentence.") == "Plain sentence."


def test_a_rating_from_the_customer_is_accepted_and_one_from_anyone_else_is_not() -> None:
    packet = json.dumps(
        {"v": 1, "id": "5d1e9b27-8a64-4c0f-b3a2-7e6f1c9d4a58", "ts": 1760000000000,
         "type": "rating", "stars": 5}
    ).encode()  # fmt: skip
    message = accept_from_browser(packet, PROTOCOL_TOPIC, from_customer=True)
    assert message is not None and message.type == "rating"
    assert accept_from_browser(packet, PROTOCOL_TOPIC, from_customer=False) is None
    bad = packet.replace(b'"stars": 5', b'"stars": 9')
    assert accept_from_browser(bad, PROTOCOL_TOPIC, from_customer=True) is None
