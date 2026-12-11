"""Builds Maya's instructions (the system prompt) from the text file in this folder."""

from pathlib import Path

from showpath_agent.meeting_state import MeetingState

PROMPTS_DIR = Path(__file__).parent


def build_instructions(state: MeetingState, product: str) -> str:
    """Fill the presenter template for one meeting."""
    template = (PROMPTS_DIR / "presenter.md").read_text(encoding="utf-8")
    values = {
        "{product}": product,
        "{customer_name}": state.customer_name or "the customer",
        "{role}": state.role or "not told yet",
    }
    for key, value in values.items():
        template = template.replace(key, value)
    return template
