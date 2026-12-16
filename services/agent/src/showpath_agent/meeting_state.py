"""What the agent remembers about one meeting.

A dataclass is a small Python class that mainly holds data (like a TypeScript interface with
default values). One MeetingState exists per meeting, inside the running agent.
"""

import uuid
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

Language = Literal["en", "ml", "hi"]
HandoffState = Literal["none", "requested", "joined", "ended"]
Speaker = Literal["customer", "maya"]

# Keep only the last few lines of conversation. Older lines are not needed and only use memory.
MAX_RECENT_TURNS = 12


class JobMetadata(BaseModel):
    """The JSON the API sends with the dispatch (services/api: create_meeting)."""

    model_config = ConfigDict(extra="ignore")

    meeting_id: uuid.UUID
    product_id: uuid.UUID
    # Older dispatches did not carry it, so it is optional. Used only for log lines.
    company_id: uuid.UUID | None = None
    language: Language = "en"
    role: str | None = None
    mode: Literal["customer", "teach"] = "customer"  # teach = only listen and record


class BadMetadataError(ValueError):
    """The dispatch did not carry valid meeting details."""


@dataclass
class Turn:
    speaker: Speaker
    text: str


@dataclass
class MeetingState:
    meeting_id: str
    product_id: str
    language: Language = "en"
    role: str | None = None
    company_id: str | None = None
    customer_name: str | None = None
    plan: list[str] = field(default_factory=list)
    active_workflow: str | None = None
    current_step: str | None = None
    current_page: str | None = None
    recent_turns: list[Turn] = field(default_factory=list)
    handoff_state: HandoffState = "none"
    mode: Literal["customer", "teach"] = "customer"

    @classmethod
    def from_metadata(cls, raw: str) -> "MeetingState":
        """Build the state from the dispatch metadata (a JSON string)."""
        try:
            meta = JobMetadata.model_validate_json(raw or "{}")
        except ValidationError as error:
            raise BadMetadataError(
                f"invalid dispatch metadata: {error.error_count()} problem(s)"
            ) from None
        return cls(
            meeting_id=str(meta.meeting_id),
            product_id=str(meta.product_id),
            language=meta.language,
            role=meta.role,
            mode=meta.mode,
            company_id=str(meta.company_id) if meta.company_id else None,
        )

    def log_fields(self) -> dict[str, str]:
        """The ids every log line of this meeting carries (never names, texts or keys)."""
        fields = {"meeting_id": self.meeting_id}
        if self.company_id:
            fields["company_id"] = self.company_id
        return fields

    def add_turn(self, speaker: Speaker, text: str) -> None:
        """Remember one line of the conversation. Empty lines are skipped."""
        text = text.strip()
        if not text:
            return
        self.recent_turns.append(Turn(speaker=speaker, text=text))
        del self.recent_turns[:-MAX_RECENT_TURNS]
