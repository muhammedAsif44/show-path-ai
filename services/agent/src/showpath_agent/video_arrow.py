"""Backup arrow: find a button on the shared-screen PICTURE (no Helper extension needed).

How, in simple words:
  1. OCR (a tool that reads words from a picture) reads every line of text and says where it is.
  2. We compare each line with the button name the step wants ("almost the same" text counts).
  3. The pixel box of the best line becomes numbers from 0 to 1: a share of the picture's width
     and height. 0 to 1 works at any picture size, so the meeting page can scale it to whatever
     size it shows the video at.

Privacy: the picture stays in memory and goes to the OCR only. Nothing here sends it anywhere or
saves it. The text OCR reads is only compared with the step's button name, then thrown away.

Limits (be honest): OCR cannot find icon-only buttons (no text) and can miss tiny or stylised
text. If the same word appears twice on the screen, the first one (top-left first) wins.
"""

import asyncio
import threading
from collections.abc import Callable
from dataclasses import dataclass
from difflib import SequenceMatcher

from PIL import Image
from showpath_protocol import StepTarget

from showpath_agent.eyes.page_detector import shrink
from showpath_agent.eyes.privacy_blur import OcrEngine, OcrLine
from showpath_agent.guide_matcher import normalize

# OCR runs on a picture at most this wide: big enough to read small text, small enough to be quick.
OCR_MAX_WIDTH = 1600
# A button is a bit bigger than its text: grow the box by this share of the line height.
PAD = 0.2
# Shorter targets are too vague to find inside a longer line of text.
MIN_PARTIAL_CHARS = 4

Box = tuple[float, float, float, float]  # x, y, width, height, each 0 to 1


@dataclass(frozen=True)
class VideoMatch:
    box: Box
    confidence: float
    text: str  # what OCR read (compared only, never sent to the AI)


def to_fractions(
    pixel_box: tuple[float, float, float, float], size: tuple[int, int], pad: float = PAD
) -> Box:
    """(left, top, right, bottom) in pixels -> (x, y, width, height) as 0 to 1 of the picture.

    Example: a 1920x1080 picture and a box from (960, 540) to (1152, 594) gives
    x=0.5, y=0.5, width=0.1, height=0.05. The box is grown a little (a button is bigger than its
    text) and kept inside the picture.
    """
    width, height = size
    if width <= 0 or height <= 0:
        return (0.0, 0.0, 0.0, 0.0)
    left, top, right, bottom = pixel_box
    grow = (bottom - top) * pad
    left, top, right, bottom = left - grow, top - grow, right + grow, bottom + grow
    x0 = min(1.0, max(0.0, left / width))
    y0 = min(1.0, max(0.0, top / height))
    x1 = min(1.0, max(0.0, right / width))
    y1 = min(1.0, max(0.0, bottom / height))
    return (round(x0, 4), round(y0, 4), round(max(0.0, x1 - x0), 4), round(max(0.0, y1 - y0), 4))


def boxes_close(a: Box, b: Box, tolerance: float = 0.02) -> bool:
    """True if two boxes are in (almost) the same place and size."""
    return all(abs(x - y) <= tolerance for x, y in zip(a, b, strict=True))


def plain_similarity(a: str, b: str) -> float:
    """0 to 1 for two texts, ignoring case and punctuation. Unlike the page matcher, a text that
    is only the START of the other ("Guest" vs "Guest Name") is NOT a good match here: on a picture
    that is usually a different label."""
    # Spaces are ignored: OCR often joins or splits words ("CheckOut" / "Check Out").
    left, right = normalize(a).replace(" ", ""), normalize(b).replace(" ", "")
    if not left or not right:
        return 0.0
    if left == right:
        return 1.0
    return SequenceMatcher(None, left, right).ratio()


def with_wrapped_lines(lines: list[OcrLine]) -> list[OcrLine]:
    """A button label that wraps onto two lines ("Mark as" / "Clean") is read as two OCR lines.
    Add a joined line for every line that sits right under another one and overlaps it."""
    joined = list(lines)
    for upper in lines:
        height = upper.box[3] - upper.box[1]
        for lower in lines:
            if lower is upper:
                continue
            gap = lower.box[1] - upper.box[3]
            overlap = min(upper.box[2], lower.box[2]) - max(upper.box[0], lower.box[0])
            narrowest = min(upper.box[2] - upper.box[0], lower.box[2] - lower.box[0])
            if (
                -0.5 * height <= gap <= 0.8 * height
                and narrowest > 0
                and overlap >= 0.5 * narrowest
            ):
                box = (
                    min(upper.box[0], lower.box[0]),
                    upper.box[1],
                    max(upper.box[2], lower.box[2]),
                    lower.box[3],
                )
                joined.append(OcrLine(text=f"{upper.text} {lower.text}", box=box))
    return joined


def _partial_box(line: OcrLine, wanted: str) -> tuple[float, float, float, float] | None:
    """If the wanted word is a whole word inside a longer line, the part of the line it covers."""
    text = line.text
    index = text.lower().find(wanted.lower())
    if index < 0:
        return None
    before = text[index - 1] if index > 0 else " "
    after_index = index + len(wanted)
    after = text[after_index] if after_index < len(text) else " "
    if before.isalnum() or after.isalnum():
        return None  # inside another word ("Sales" in "Wholesales")
    left, top, right, bottom = line.box
    char_width = (right - left) / max(len(text), 1)
    return (left + index * char_width, top, left + after_index * char_width, bottom)


def find_in_lines(
    target: StepTarget, lines: list[OcrLine], size: tuple[int, int], threshold: float
) -> VideoMatch | None:
    """The best OCR line for the target, or None if nothing is alike enough."""
    wanted = [value for value in (target.text, target.aria_label) if value]
    best: tuple[float, tuple[float, float, float, float], str] | None = None
    # Reading order (top to bottom, left to right) decides ties.
    for line in sorted(
        with_wrapped_lines(lines), key=lambda item: (round(item.box[1] / 10), item.box[0])
    ):
        if not normalize(line.text):
            continue
        for name in wanted:
            score = plain_similarity(name, line.text)
            pixel_box = line.box
            if score < threshold and len(normalize(name)) >= MIN_PARTIAL_CHARS:
                part = _partial_box(line, name)
                if part is not None:
                    score, pixel_box = 0.9, part
            if score >= threshold and (best is None or score > best[0]):
                best = (score, pixel_box, line.text)
    if best is None:
        return None
    score, pixel_box, text = best
    return VideoMatch(box=to_fractions(pixel_box, size), confidence=round(score, 3), text=text)


class LockedOcr:
    """One OCR engine used by two callers (the privacy blur and this locator) without clashing."""

    def __init__(self, engine: OcrEngine) -> None:
        self._engine = engine
        self._lock = threading.Lock()

    def read(self, image: Image.Image) -> list[OcrLine]:
        with self._lock:
            return self._engine.read(image)


class VideoLocator:
    """Finds a step's button on the newest shared-screen picture."""

    def __init__(
        self,
        ocr: OcrEngine,
        latest_frame: Callable[[], Image.Image | None],
        threshold: float,
    ) -> None:
        self._ocr = ocr
        self._latest_frame = latest_frame
        self._threshold = threshold

    async def locate(self, target: StepTarget) -> VideoMatch | None:
        image = self._latest_frame()
        if image is None:
            return None
        small = shrink(image, OCR_MAX_WIDTH)
        # OCR takes a moment: run it off the event loop so the voice never stutters.
        lines = await asyncio.to_thread(self._ocr.read, small)
        return find_in_lines(target, lines, small.size, self._threshold)
