"""How long each answer took, so we can make Maya fast.

For one answer we record (all in seconds):
  end_of_turn: customer stopped talking -> we decided they had finished
  llm_first:   request sent to Claude -> its first word came back
  tts_first:   first text sent to the voice -> first sound came back
  total:       customer stopped talking -> Maya's voice started
plus how many tokens Claude used. Never stores what anybody said.
"""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class TurnTiming:
    end_of_turn: float | None = None
    llm_first: float | None = None
    tts_first: float | None = None
    total: float | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, int | float) else None


@dataclass
class TimingTracker:
    """Collects the numbers for one meeting. LiveKit gives them to us in a few pieces."""

    turns: int = 0
    _current: TurnTiming = field(default_factory=TurnTiming)

    def on_user_metrics(self, metrics: dict[str, Any] | None) -> None:
        self._current.end_of_turn = _number((metrics or {}).get("end_of_turn_delay"))

    def on_llm_tokens(self, prompt_tokens: int, completion_tokens: int) -> None:
        self._current.prompt_tokens += prompt_tokens
        self._current.completion_tokens += completion_tokens

    def on_assistant_metrics(self, metrics: dict[str, Any] | None) -> TurnTiming:
        """Called when Maya finished an answer. Returns the finished record and starts a new one."""
        m = metrics or {}
        record = self._current
        record.llm_first = _number(m.get("llm_node_ttft"))
        record.tts_first = _number(m.get("tts_node_ttfb"))
        record.total = _number(m.get("e2e_latency"))
        self.turns += 1
        self._current = TurnTiming()
        return record


def summary(turn: int, record: TurnTiming) -> str:
    """One short console line, for example
    "turn 3 | end of turn 0.42s | Claude first word 0.71s | first audio 0.28s | total 1.52s
    | tokens 812+24" (on one line).
    """

    def sec(value: float | None) -> str:
        return f"{value:.2f}s" if value is not None else "-"

    return (
        f"turn {turn} | end of turn {sec(record.end_of_turn)}"
        f" | Claude first word {sec(record.llm_first)}"
        f" | first audio {sec(record.tts_first)} | total {sec(record.total)}"
        f" | tokens {record.prompt_tokens}+{record.completion_tokens}"
    )
