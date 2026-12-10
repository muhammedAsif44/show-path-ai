"""Builds Maya's instructions (the system prompt) from the text files in this folder."""

from pathlib import Path

from showpath_agent.meeting_state import MeetingState

PROMPTS_DIR = Path(__file__).parent
NO_FACTS = (
    "(No product facts yet. For every product question, say you are not sure and offer the team.)"
)


def load_facts(path: Path = PROMPTS_DIR / "product_facts.md") -> list[str]:
    """Real facts only: comments, empty lines and EDIT ME placeholders are skipped."""
    facts = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line.startswith("- ") or "EDIT ME" in line:
            continue
        facts.append(line[2:].strip())
    return [f for f in facts if f]


def build_instructions(state: MeetingState, product: str, facts: list[str]) -> str:
    """Fill the presenter template for one meeting."""
    template = (PROMPTS_DIR / "presenter.md").read_text(encoding="utf-8")
    values = {
        "{product}": product,
        "{customer_name}": state.customer_name or "the customer",
        "{role}": state.role or "not told yet",
        "{facts}": "\n".join(f"- {fact}" for fact in facts) if facts else NO_FACTS,
    }
    for key, value in values.items():
        template = template.replace(key, value)
    return template
