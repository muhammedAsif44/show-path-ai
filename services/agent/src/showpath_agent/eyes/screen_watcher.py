"""ScreenWatcher: turns the stream of screen pictures into "which page is it?" answers.

Rules it enforces:
  - at most one frame per `min_interval_s` is even looked at;
  - a picture is only sent for checking when the screen CHANGED and has stayed still for `settle_s`;
  - one check at a time; the answer is remembered until the screen changes again;
  - if a check takes longer than `filler_after_s`, `on_slow` fires so Maya can say "Let me look";
  - pictures are never written anywhere.
"""

import asyncio
import contextlib
import logging
import time
from collections.abc import Callable

from PIL import Image

from showpath_agent.eyes.frame_sampler import FrameSampler
from showpath_agent.eyes.page_detector import UNKNOWN, PageDetector, PageResult

log = logging.getLogger("showpath_agent.eyes")

# A page.snapshot from the Helper that arrives this soon after a change replaces the vision check.
SNAPSHOT_FRESH_S = 3.0
# A failed check (network, Google busy) is tried again this many times, a few seconds apart.
MAX_RETRIES = 3
RETRY_AFTER_S = 3.0


class ScreenWatcher:
    def __init__(
        self,
        detector: PageDetector,
        sampler: FrameSampler,
        *,
        min_interval_s: float,
        settle_s: float,
        filler_after_s: float,
        on_looking: Callable[[bool], None],
        on_slow: Callable[[], None],
        meeting_id: str,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._detector = detector
        self._sampler = sampler
        self._min_interval = min_interval_s
        self._settle = settle_s
        self._filler_after = filler_after_s
        self._on_looking = on_looking
        self._on_slow = on_slow
        self._fields = {"meeting_id": meeting_id}
        self._clock = clock
        self._lock = asyncio.Lock()
        self._last_frame_at = -1e9
        self._last_change_at = 0.0
        self._snapshot_at = -1e9
        self._dirty = False
        self._announce = False
        self._retries = 0
        self._sharing = False
        self.current: PageResult = UNKNOWN
        self.vision_calls = 0

    @property
    def sharing(self) -> bool:
        return self._sharing

    def wants_frame(self) -> bool:
        """Cheap check made BEFORE converting a video frame, so skipped frames cost nothing."""
        return self._clock() - self._last_frame_at >= self._min_interval

    def on_frame(self, image: Image.Image) -> None:
        self._sharing = True
        self._last_frame_at = self._clock()
        if self._sampler.push(image):
            self._dirty = True
            self._retries = 0
            self._last_change_at = self._clock()

    def on_snapshot(self, result: PageResult) -> None:
        """The Helper told us the page, so the picture is not needed for this change."""
        self.current = result
        self._snapshot_at = self._clock()
        self._dirty = False

    def stop(self) -> None:
        """Sharing ended: forget the picture and the answer."""
        self._sampler.clear()
        self._sharing = False
        self._dirty = False
        self.current = UNKNOWN

    async def run(self) -> None:
        """Background loop: check the screen after it changes and settles."""
        while True:
            await asyncio.sleep(0.25)
            if self._dirty and self._clock() - self._last_change_at >= self._settle:
                await self.refresh()

    async def refresh(self, announce: bool = False) -> PageResult:
        """Make sure the answer matches the current screen. Used by the loop and by tools.

        announce=True (a tool is waiting for the answer): say a filler if it takes too long."""
        if announce:
            self._announce = True
        try:
            return await self._refresh_locked()
        finally:
            self._announce = False

    async def _refresh_locked(self) -> PageResult:
        async with self._lock:
            image = self._sampler.latest
            if not self._dirty or image is None:
                return self.current
            wait = self._settle - (self._clock() - self._last_change_at)
            if wait > 0:  # the screen changed a moment ago: let it finish drawing
                await asyncio.sleep(wait)
                image = self._sampler.latest or image
            self._dirty = False
            if self._clock() - self._snapshot_at < SNAPSHOT_FRESH_S:
                return self.current
            await self._check(image)
            return self.current

    async def _check(self, image: Image.Image) -> None:
        self.vision_calls += 1
        # One log line per vision call, with no content: this is how you see "only on change".
        log.info("vision call #%d (screen changed)", self.vision_calls, extra=self._fields)
        self._on_looking(True)
        filler = asyncio.create_task(self._filler_timer())
        try:
            previous = self.current.page_id
            self.current = await self._detector.from_image(image, previous)
        except Exception as error:  # a failed check must never crash the meeting
            log.warning(
                "screen check failed: %s",
                str(error)[:200] or type(error).__name__,
                extra=self._fields,
            )
            self.current = UNKNOWN
            if self._retries < MAX_RETRIES:  # try the same picture again shortly
                self._retries += 1
                self._dirty = True
                self._last_change_at = self._clock() + RETRY_AFTER_S - self._settle
        else:
            log.info(
                "vision result: page=%s confidence=%.2f source=%s",
                self.current.page_id,
                self.current.confidence,
                self.current.source,
                extra=self._fields,
            )
        finally:
            filler.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await filler
            self._on_looking(False)

    async def _filler_timer(self) -> None:
        await asyncio.sleep(self._filler_after)
        if self._announce:
            self._on_slow()
