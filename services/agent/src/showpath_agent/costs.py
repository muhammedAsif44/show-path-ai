"""Count what one meeting used, to know its cost. Numbers only, never content."""

import time
from collections.abc import Callable
from typing import Any


class UsageMeter:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._avatar_since: float | None = None
        self._avatar_seconds = 0.0
        self.stt_seconds = 0.0
        self.tts_characters = 0
        self.llm_input_tokens = 0
        self.llm_output_tokens = 0

    def on_metrics(self, metrics: Any) -> None:
        """Any provider's "metrics_collected" event: read the fields that exist."""
        kind = getattr(metrics, "type", "")
        if kind == "stt_metrics":
            self.stt_seconds += metrics.audio_duration
        elif kind == "tts_metrics":
            self.tts_characters += metrics.characters_count
        elif kind == "llm_metrics":
            self.llm_input_tokens += metrics.prompt_tokens
            self.llm_output_tokens += metrics.completion_tokens

    def avatar_started(self) -> None:
        self._avatar_since = self._clock()

    def avatar_stopped(self) -> None:
        if self._avatar_since is not None:
            self._avatar_seconds += self._clock() - self._avatar_since
            self._avatar_since = None

    def totals(self) -> dict[str, float]:
        running = self._clock() - self._avatar_since if self._avatar_since is not None else 0.0
        return {
            "avatar_minutes": round((self._avatar_seconds + running) / 60, 2),
            "speech_to_text_minutes": round(self.stt_seconds / 60, 2),
            "voice_characters": self.tts_characters,
            "ai_input_tokens": self.llm_input_tokens,
            "ai_output_tokens": self.llm_output_tokens,
        }
