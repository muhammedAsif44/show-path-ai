"""Every example in packages/protocol/examples must behave as expected.

valid/*.json   -> must be accepted, and survive a round trip (parse -> dump -> same JSON)
invalid/*.json -> must be rejected
The file name prefix says which format to use: message.*, page_card.* or workflow.*
"""

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from showpath_protocol import (
    AGENT_TO_CLIENT_TYPES,
    CLIENT_TO_AGENT_TYPES,
    PageCard,
    Workflow,
    dump_message,
    parse_message,
)

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


def load(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def validate(path: Path) -> BaseModel:
    data = load(path)
    if path.name.startswith("page_card."):
        return PageCard.model_validate(data)
    if path.name.startswith("workflow."):
        return Workflow.model_validate(data)
    return parse_message(data)


def files(kind: str) -> list[Path]:
    found = sorted((EXAMPLES / kind).glob("*.json"))
    assert found, f"no examples found in {EXAMPLES / kind}"
    return found


@pytest.mark.parametrize("path", files("valid"), ids=lambda p: p.name)
def test_valid_example_is_accepted_and_round_trips(path: Path) -> None:
    model = validate(path)
    assert model.model_dump(mode="json", exclude_unset=True) == load(path)


@pytest.mark.parametrize("path", files("invalid"), ids=lambda p: p.name)
def test_invalid_example_is_rejected(path: Path) -> None:
    with pytest.raises(ValidationError):
        validate(path)


def test_parse_message_picks_class_by_type() -> None:
    raw = (EXAMPLES / "valid" / "message.chat.json").read_text(encoding="utf-8")
    message = parse_message(raw)
    assert type(message).__name__ == "ChatMessage"
    assert json.loads(dump_message(message)) == json.loads(raw)


def test_workflow_step_optional_defaults_to_false() -> None:
    workflow = Workflow.model_validate(load(EXAMPLES / "valid" / "workflow.create_invoice.json"))
    assert workflow.steps[0].optional is False


def test_directions_cover_every_message_once() -> None:
    assert not AGENT_TO_CLIENT_TYPES & CLIENT_TO_AGENT_TYPES
    assert "arrow.show" in AGENT_TO_CLIENT_TYPES
    assert "page.snapshot" in CLIENT_TO_AGENT_TYPES
    assert len(AGENT_TO_CLIENT_TYPES | CLIENT_TO_AGENT_TYPES) == 11
