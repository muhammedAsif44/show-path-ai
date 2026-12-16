"""Builds Maya's instructions (the system prompt) from the text file in this folder."""

from pathlib import Path

from showpath_agent.languages import NAMES
from showpath_agent.meeting_state import MeetingState
from showpath_agent.presenter import Presenter

PROMPTS_DIR = Path(__file__).parent


def build_instructions(
    state: MeetingState, product: str, presenter: Presenter | None = None, plan: str = ""
) -> str:
    """Fill the presenter template for one meeting."""
    template = (PROMPTS_DIR / "presenter.md").read_text(encoding="utf-8")
    presenter = presenter or Presenter()
    tone = {"formal": "polite and formal", "friendly": "warm and friendly"}
    values = {
        "{presenter_name}": presenter.name,
        "{tone}": tone.get(presenter.tone, tone["friendly"]),
        "{product}": product,
        "{customer_name}": state.customer_name or "the customer",
        "{language}": NAMES[state.language],
        "{role}": state.role or "not told yet",
    }
    for key, value in values.items():
        template = template.replace(key, value)
    if plan:  # from plan.PlanTracker.summary(): the customer's learning plan
        template += f"\n\n## Learning plan\n{plan}\n"
    return template
