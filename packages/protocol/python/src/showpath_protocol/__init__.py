"""Showpath data-channel messages and data formats as Pydantic models.

The classes in models.py are generated from packages/protocol/schema (run `pnpm protocol:gen`).
This file only adds small helpers on top.
"""

from typing import Any

from showpath_protocol.directions import AGENT_TO_CLIENT_TYPES, CLIENT_TO_AGENT_TYPES
from showpath_protocol.models import (
    ArrowClearMessage,
    ArrowShowMessage,
    ArrowTarget,
    CaptionMessage,
    ChatMessage,
    ClickedElement,
    ClickMessage,
    Fraction,
    HandoffMessage,
    HelperStatusMessage,
    Message,
    PageCard,
    PageCardElement,
    PageChangedMessage,
    PageElement,
    PageSnapshotMessage,
    PlanItem,
    PlanUpdateMessage,
    RatingMessage,
    StaffReleaseMessage,
    StatusMessage,
    StepTarget,
    Workflow,
    WorkflowStep,
)

AnyMessage = (
    ArrowShowMessage
    | ArrowClearMessage
    | StatusMessage
    | PlanUpdateMessage
    | CaptionMessage
    | HandoffMessage
    | PageSnapshotMessage
    | PageChangedMessage
    | ClickMessage
    | HelperStatusMessage
    | ChatMessage
    | StaffReleaseMessage
    | RatingMessage
)


def parse_message(data: str | bytes | dict[str, Any]) -> AnyMessage:
    """Check a message and return the right class for its "type".

    Accepts raw JSON (str/bytes) or an already-decoded dict.
    Raises pydantic.ValidationError if the message is not valid.
    """
    if isinstance(data, str | bytes):
        message: AnyMessage = Message.model_validate_json(data).root
    else:
        message = Message.model_validate(data).root
    return message


def dump_message(message: AnyMessage) -> str:
    """Turn a message into JSON text, ready to send.

    Optional fields that were not set are left out.
    """
    return message.model_dump_json(exclude_unset=True)


__all__ = [
    "AGENT_TO_CLIENT_TYPES",
    "CLIENT_TO_AGENT_TYPES",
    "AnyMessage",
    "ArrowClearMessage",
    "ArrowShowMessage",
    "ArrowTarget",
    "CaptionMessage",
    "ChatMessage",
    "ClickMessage",
    "ClickedElement",
    "Fraction",
    "HandoffMessage",
    "HelperStatusMessage",
    "Message",
    "PageCard",
    "PageCardElement",
    "PageChangedMessage",
    "PageElement",
    "PageSnapshotMessage",
    "PlanItem",
    "PlanUpdateMessage",
    "RatingMessage",
    "StaffReleaseMessage",
    "StatusMessage",
    "StepTarget",
    "Workflow",
    "WorkflowStep",
    "dump_message",
    "parse_message",
]
