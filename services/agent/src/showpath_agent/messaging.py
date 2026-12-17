"""Protocol messages between the agent and the browser (packages/protocol).

Pure functions only (no LiveKit inside), so they are easy to test.
  - build `status`, `caption` and `handoff` messages for the browser
  - check messages that arrive from the browser
"""

import re
import time
import uuid
from typing import Literal

from pydantic import ValidationError
from showpath_protocol import (
    CLIENT_TO_AGENT_TYPES,
    AnyMessage,
    ArrowClearMessage,
    ArrowShowMessage,
    ArrowTarget,
    CaptionMessage,
    HandoffMessage,
    StaffReleaseMessage,
    StatusMessage,
    dump_message,
    parse_message,
)

from showpath_agent.meeting_state import Language

# Same topic as apps/meet (src/lib/config.ts) and docs/PROTOCOL.md.
PROTOCOL_TOPIC = "showpath.v1"
# LiveKit reliable data packets hold up to 15 KiB.
MAX_PACKET_BYTES = 15 * 1024

BrowserStatus = Literal["thinking", "speaking", "looking", "waiting_click", "idle"]

# LiveKit agent states: initializing, idle, listening, thinking, speaking.
_STATE_TO_STATUS: dict[str, BrowserStatus] = {
    "initializing": "idle",
    "idle": "idle",
    "listening": "idle",
    "thinking": "thinking",
    "speaking": "speaking",
}


_MD_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_MD_MARKS = re.compile(r"(\*{1,3}|_{2,3}|`+)")
_MD_LINE_START = re.compile(r"^\s*(?:#{1,6}\s+|[-*+]\s+|\d+\.\s+)", re.MULTILINE)


# Free models sometimes send long runs of invisible characters. The zero-width joiner (U+200D)
# is kept: Malayalam and Hindi need it.
_INVISIBLE = re.compile("[\u200b\u2060\ufeff]+")


def strip_markdown(text: str) -> str:
    """Plain text for captions. The AI sometimes writes **bold** even though the prompt says not to.
    (LiveKit already removes markdown before the voice; this is for the words shown on screen.)"""
    text = _INVISIBLE.sub("", text)
    text = _MD_LINK.sub(r"\1", text)
    text = _MD_LINE_START.sub("", text)
    return _MD_MARKS.sub("", text).strip()


def _envelope() -> dict[str, object]:
    return {"v": 1, "id": str(uuid.uuid4()), "ts": int(time.time() * 1000)}


def status_for(agent_state: str) -> BrowserStatus | None:
    """Turn a LiveKit agent state into the status the browser shows. None = unknown state."""
    return _STATE_TO_STATUS.get(agent_state)


def build_status(status: BrowserStatus) -> StatusMessage:
    message = parse_message({**_envelope(), "type": "status", "state": status})
    assert isinstance(message, StatusMessage)
    return message


def build_arrow_show(
    step_id: str, label: str, target: ArrowTarget, mode: Literal["dom", "video"] = "dom"
) -> ArrowShowMessage:
    """Show an arrow. mode "dom": the Helper draws it on the real page. mode "video": the meeting
    page draws it over the shared-screen video, using target.box (0 to 1 of the picture)."""
    message = parse_message(
        {
            **_envelope(),
            "type": "arrow.show",
            "step_id": step_id,
            "label": label,
            "mode": mode,
            "target": target.model_dump(mode="json", exclude_none=True),
        }
    )
    assert isinstance(message, ArrowShowMessage)
    return message


def build_arrow_clear(step_id: str | None = None) -> ArrowClearMessage:
    body: dict[str, object] = {**_envelope(), "type": "arrow.clear"}
    if step_id is not None:
        body["step_id"] = step_id
    message = parse_message(body)
    assert isinstance(message, ArrowClearMessage)
    return message


CaptionSpeaker = Literal["presenter", "customer", "staff"]


def build_caption(
    text: str, language: Language, final: bool, speaker: CaptionSpeaker | None = None
) -> CaptionMessage:
    data: dict[str, object] = {
        **_envelope(),
        "type": "caption",
        "text": text,
        "lang": language,
        "final": final,
    }
    if speaker is not None:  # missing = the AI presenter (older browsers expect that)
        data["speaker"] = speaker
    message = parse_message(data)
    assert isinstance(message, CaptionMessage)
    return message


def build_handoff(
    state: Literal["requested", "joined", "ended"], staff_name: str | None = None
) -> HandoffMessage:
    data: dict[str, object] = {**_envelope(), "type": "handoff", "state": state}
    if staff_name:
        data["staff_name"] = staff_name[:80]
    message = parse_message(data)
    assert isinstance(message, HandoffMessage)
    return message


def encode(message: AnyMessage) -> bytes:
    """JSON bytes ready to send. Raises ValueError if too big for one LiveKit packet."""
    data = dump_message(message).encode("utf-8")
    if len(data) > MAX_PACKET_BYTES:
        raise ValueError("message is bigger than 15 KiB")
    return data


def accept_from_browser(data: bytes, topic: str | None, from_customer: bool) -> AnyMessage | None:
    """Check a data packet from the room. Returns the message, or None if it must be ignored.

    Accepted only when: our topic, sent by the customer (not another agent), valid protocol JSON,
    and a type the browser is allowed to send. Its text is data, never instructions.
    """
    if topic != PROTOCOL_TOPIC or not from_customer:
        return None
    try:
        message = parse_message(data)
    except (ValidationError, ValueError):
        return None
    if message.type not in CLIENT_TO_AGENT_TYPES:
        return None
    return message


def accept_from_staff(data: bytes, topic: str | None) -> StaffReleaseMessage | None:
    """A team member's browser may send only one thing: "let Maya continue"."""
    if topic != PROTOCOL_TOPIC:
        return None
    try:
        message = parse_message(data)
    except (ValidationError, ValueError):
        return None
    return message if isinstance(message, StaffReleaseMessage) else None
