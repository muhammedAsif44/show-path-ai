"""Collect the text of the meeting and send it to the API in small batches.

Lines are kept in memory and sent every FLUSH_S seconds (or when BATCH_LINES are waiting), and a
last time when the meeting ends. If sending fails, the lines are kept for the next try (up to
MAX_WAITING, then the oldest are dropped, so memory never grows without end). Only text: never
audio or pictures. The API blurs numbers and emails again and honours the retention setting.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal

log = logging.getLogger("showpath_agent")

Speaker = Literal["customer", "presenter", "staff"]
FLUSH_S = 10.0
BATCH_LINES = 20
MAX_WAITING = 400


@dataclass
class Line:
    speaker: Speaker
    name: str
    text: str
    at_ms: int

    def payload(self) -> dict[str, object]:
        return {"speaker": self.speaker, "name": self.name, "text": self.text, "at_ms": self.at_ms}


Sender = Callable[[list[dict[str, object]]], Awaitable[None]]


class Transcript:
    def __init__(self, sender: Sender, clock: Callable[[], float] = time.time) -> None:
        self._send = sender
        self._clock = clock
        self.waiting: list[Line] = []
        self._lock = asyncio.Lock()

    def add(self, speaker: Speaker, name: str, text: str) -> None:
        text = " ".join(text.split())
        if not text:
            return
        self.waiting.append(Line(speaker, name, text[:2000], int(self._clock() * 1000)))
        del self.waiting[:-MAX_WAITING]

    @property
    def full(self) -> bool:
        return len(self.waiting) >= BATCH_LINES

    async def flush(self) -> int:
        """Send what is waiting. Returns how many lines went out (0 on failure)."""
        async with self._lock:
            if not self.waiting:
                return 0
            batch = self.waiting[:200]
            try:
                await self._send([line.payload() for line in batch])
            except Exception as error:  # keep the lines; try again next time
                log.warning("transcript not saved yet: %s", type(error).__name__)
                return 0
            del self.waiting[: len(batch)]
            return len(batch)

    async def run(self) -> None:
        """Background loop: flush every FLUSH_S seconds."""
        while True:
            await asyncio.sleep(FLUSH_S)
            await self.flush()
