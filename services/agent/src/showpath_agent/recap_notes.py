"""Questions and short answers of one meeting, for the recap email. Plain code, no AI.

Only real questions are kept ("yes" or "okay" is not a question), each answer is cut to its first
two sentences, and emails and numbers are blurred before anything leaves the agent.
"""

import re
from dataclasses import dataclass, field

MAX_PAIRS = 20
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_NUMBER = re.compile(r"\d[\d\s\-/.,]{2,}\d")
_SENTENCE = re.compile(r"(?<=[.!?।])\s+")
QUESTION_WORDS = (
    "how", "what", "where", "why", "when", "which", "who", "can", "could", "do", "does",
    "is", "are", "should", "will", "would",
)  # fmt: skip


def blur(text: str) -> str:
    return _NUMBER.sub("[number]", _EMAIL.sub("[email]", text))


def is_question(text: str) -> bool:
    words = text.strip().split()
    if text.strip().endswith("?"):
        return len(words) >= 2
    return len(words) >= 4 and words[0].lower().strip(",") in QUESTION_WORDS


def short_answer(text: str) -> str:
    sentences = _SENTENCE.split(" ".join(text.split()))
    return " ".join(sentences[:2])[:400]


@dataclass
class QaLog:
    pairs: list[tuple[str, str]] = field(default_factory=list)
    _pending: str | None = None

    def customer(self, text: str) -> None:
        self._pending = text.strip() if is_question(text) else None

    def presenter(self, text: str) -> None:
        if self._pending is None or not text.strip() or len(self.pairs) >= MAX_PAIRS:
            return
        self.pairs.append((blur(self._pending)[:500], blur(short_answer(text))))
        self._pending = None

    def payload(self) -> list[dict[str, str]]:
        return [{"question": q, "answer": a} for q, a in self.pairs]
