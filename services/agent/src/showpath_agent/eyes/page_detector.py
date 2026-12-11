"""PageDetector: which page of the product is the customer looking at?

Two ways, same answer shape:
  a) from a "page.snapshot" sent by the Helper extension (URL + headings) -> ask the API to match.
  b) from a picture: blur it, shrink it, ask the vision model to choose among the product's pages.

Whatever the vision model returns is untrusted: page_id must be one of the offered ids, text is
trimmed, and the confidence is limited to 0..1.
"""

import asyncio
import io
import json
import re
from dataclasses import dataclass, field
from typing import Literal

from PIL import Image

from showpath_agent.eyes.privacy_blur import OcrFailed, PrivacyBlur
from showpath_agent.knowledge_client import KnowledgeClient
from showpath_agent.providers.vision import PageChoice, VisionProvider

# OCR runs on a picture at most this wide: big enough to read small text, small enough to be quick.
OCR_MAX_WIDTH = 1600
MAX_ELEMENTS = 20
MAX_ELEMENT_CHARS = 80
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


@dataclass(frozen=True)
class PageResult:
    page_id: str | None
    confidence: float
    title: str = ""
    visible_elements: list[str] = field(default_factory=list)
    source: Literal["snapshot", "vision", "none"] = "none"

    @property
    def known(self) -> bool:
        return self.page_id is not None


UNKNOWN = PageResult(page_id=None, confidence=0.0)


def shrink(image: Image.Image, max_width: int) -> Image.Image:
    if image.width <= max_width:
        return image
    height = max(1, round(image.height * max_width / image.width))
    return image.resize((max_width, height), Image.Resampling.LANCZOS)


def parse_answer(raw: str, titles: dict[str, str], min_confidence: float) -> PageResult:
    """Check the vision model's JSON. Anything odd becomes "unknown"."""
    try:
        data = json.loads(raw)
        page_id = data.get("page_id")
        confidence = float(data.get("confidence", 0))
        elements_raw = data.get("visible_elements", [])
    except (ValueError, TypeError, AttributeError):
        return UNKNOWN
    elements = [
        _CONTROL.sub(" ", e).strip()[:MAX_ELEMENT_CHARS]
        for e in (elements_raw if isinstance(elements_raw, list) else [])
        if isinstance(e, str) and e.strip()
    ][:MAX_ELEMENTS]
    confidence = min(max(confidence, 0.0), 1.0)
    known = isinstance(page_id, str) and page_id in titles and confidence >= min_confidence
    return PageResult(
        page_id=page_id if known else None,
        confidence=confidence,
        title=titles[page_id] if known else "",
        visible_elements=elements,
        source="vision",
    )


class PageDetector:
    def __init__(
        self,
        knowledge: KnowledgeClient,
        vision: VisionProvider,
        blur: PrivacyBlur,
        max_width: int,
        candidates: int,
        min_confidence: float,
    ) -> None:
        self._knowledge = knowledge
        self._vision = vision
        self._blur = blur
        self._max_width = max_width
        self._candidates = candidates
        self._min_confidence = min_confidence

    async def from_snapshot(
        self, url: str, headings: list[str], element_names: list[str]
    ) -> PageResult:
        """Way (a): the Helper told us the address and headings."""
        found = await self._knowledge.match_page(url, headings)
        if found is None:
            return PageResult(page_id=None, confidence=0.0, source="snapshot")
        page, score = found
        return PageResult(
            page_id=str(page["key"]),
            title=str(page.get("title", "")),
            confidence=min(max(score, 0.0), 1.0),
            visible_elements=element_names[:MAX_ELEMENTS],
            source="snapshot",
        )

    async def from_image(self, image: Image.Image, previous_page: str | None = None) -> PageResult:
        """Way (b): blur, shrink, then ask the vision model. Never sends an unblurred picture."""
        pages = await self._knowledge.list_pages(self._candidates)
        if not pages:
            return UNKNOWN
        if previous_page is not None:  # the page we saw last is the most likely answer: list first
            pages.sort(key=lambda p: p["key"] != previous_page)
        choices = [
            PageChoice(
                key=str(p["key"]),
                title=str(p["title"]),
                description=str(p.get("description", "")),
                headings=tuple(str(h) for h in p.get("headings", [])),
            )
            for p in pages
        ]
        try:
            # Blur at a readable size first, then shrink: tiny text must be found before it is lost.
            blurred, _ = await asyncio.to_thread(self._blur.apply, shrink(image, OCR_MAX_WIDTH))
        except OcrFailed:
            return UNKNOWN
        buffer = io.BytesIO()
        shrink(blurred, self._max_width).save(buffer, format="PNG")
        raw = await self._vision.detect_page(buffer.getvalue(), choices)
        return parse_answer(raw, {c.key: c.title for c in choices}, self._min_confidence)
