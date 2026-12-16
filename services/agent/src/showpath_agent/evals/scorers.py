"""Pure scoring rules. No AI and no network, so they are easy to test and to trust.

A "check" returns True (pass) or False (fail). The runner counts them into scores.
"""

import re
from dataclasses import dataclass


def normalise(text: str) -> str:
    """Lowercase, curly quotes and dashes made plain, spaces squeezed. So 'Don’t' equals "don't"."""
    text = text.replace("’", "'").replace("‘", "'").replace("–", "-")
    text = text.replace("—", "-").replace(" ", " ").replace(" ", " ")
    return re.sub(r"\s+", " ", text).strip().lower()


NOT_SURE_PHRASES = ("not sure", "connect you with", "don't have that", "cannot find")


def says_not_sure(answer: str) -> bool:
    """True if the answer admits it does not know (Maya's own phrase or a close one)."""
    text = normalise(answer)
    return any(phrase in text for phrase in NOT_SURE_PHRASES)


def missing_facts(answer: str, facts: list[str]) -> list[str]:
    """The expected words that are NOT in the answer (empty list = all present)."""
    text = normalise(answer)
    return [fact for fact in facts if normalise(fact) not in text]


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: str
    result: str


def opened_workflow(workflow_name: str, calls: list[ToolCall]) -> bool:
    """True if the brain opened this task (read it, or started guiding it)."""
    wanted = f"task: {normalise(workflow_name)}"
    return any(
        call.name in ("get_workflow", "start_workflow")
        and normalise(call.result).startswith(wanted)
        for call in calls
    )


@dataclass(frozen=True)
class Score:
    name: str
    passed: int
    total: int
    unanswered: int = 0  # items that got no answer at all (service busy): not counted as wrong

    @property
    def value(self) -> float | None:
        """passed / answered, or None if nothing could be measured."""
        answered = self.total - self.unanswered
        return self.passed / answered if answered > 0 else None

    def meets(self, minimum: float) -> bool:
        value = self.value
        return value is not None and value >= minimum
