"""The hint ladder for "Now you try" practice. Plain code, no AI.

While the customer practises a task alone, the guide shows no arrows. If they make no progress
for a while, help comes one level at a time:

    level 0  no help (the customer works alone)
    level 1  a short spoken tip, e.g. "It's under Front desk"
    level 2  the arrow for this step
    level 3  full step-by-step guidance for the rest of the task

Progress (a right click, or reaching the step's page) restarts the timer. A new step starts again
at level 0, unless level 3 was reached: then the guide leads to the end.
"""

from dataclasses import dataclass

TIP, ARROW, FULL = 1, 2, 3


@dataclass
class HintLadder:
    after_s: float  # no progress for this long: next level
    wrong_page_after_s: float  # sooner when the customer is on a page the step is not on
    last_progress: float
    level: int = 0

    def progress(self, now: float) -> None:
        self.last_progress = now

    def next_step(self, now: float) -> None:
        self.last_progress = now
        if self.level < FULL:
            self.level = 0

    def due(self, now: float, wrong_page: bool) -> int | None:
        """The new level if it is time for more help, else None."""
        if self.level >= FULL:
            return None
        wait = self.wrong_page_after_s if wrong_page else self.after_s
        if now - self.last_progress < wait:
            return None
        self.level += 1
        self.last_progress = now  # the next level comes after another full wait
        return self.level
