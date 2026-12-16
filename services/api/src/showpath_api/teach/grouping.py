"""Turn the recorded events into pages and numbered clicks. Plain code, no AI.

The AI later only gets these numbers, so it can never invent a button or a page.
"""

import re
from dataclasses import dataclass, field
from typing import Any

from showpath_api.knowledge.pages import path_of

MAX_NAME = 80
MAX_SPEECH = 300

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_NUMBER = re.compile(r"\+?\d[\d ,.\-]{2,}\d")
_ID_PART = re.compile(r"^(?:\d+|[0-9a-f]{8}-[0-9a-f-]{27}|[0-9a-f]{16,})$", re.IGNORECASE)


def redact(text: str) -> str:
    """Hide emails and numbers (phones, amounts, ids) before anything is stored or sent."""
    return _NUMBER.sub("[number]", _EMAIL.sub("[email]", text))


def url_pattern(url: str) -> str:
    """'/bookings/123?x=1' -> '/bookings/:id' so one page is not counted once per record."""
    parts = path_of(url).strip("/").split("/")
    return "/" + "/".join(":id" if _ID_PART.match(p) else p for p in parts)


@dataclass
class Element:
    name: str
    role: str


@dataclass
class Page:
    url: str
    title: str
    headings: list[str] = field(default_factory=list)
    elements: list[Element] = field(default_factory=list)
    speech: list[str] = field(default_factory=list)
    screenshot_key: str | None = None


@dataclass
class Click:
    page: int
    element: int
    speech: str  # what the expert said just before this click


@dataclass
class Session:
    pages: list[Page]
    clicks: list[Click]


@dataclass
class Event:
    kind: str
    data: dict[str, Any]
    screenshot_key: str | None = None


def _clean(value: Any, limit: int) -> str:
    return redact(" ".join(str(value or "").split()))[:limit]


def group(events: list[Event]) -> Session:
    pages: list[Page] = []
    clicks: list[Click] = []
    by_url: dict[str, int] = {}
    current: int | None = None
    said: list[str] = []  # spoken since the last click

    for event in events:
        if event.kind == "snapshot":
            url = url_pattern(str(event.data.get("url") or "/"))
            headings = [h for h in (_clean(h, 100) for h in event.data.get("headings") or []) if h][
                :10
            ]
            if url not in by_url:
                by_url[url] = len(pages)
                title = headings[0] if headings else _clean(event.data.get("title"), 100) or url
                pages.append(Page(url=url, title=title, headings=headings))
            current = by_url[url]
            pages[current].screenshot_key = pages[current].screenshot_key or event.screenshot_key
        elif event.kind == "speech":
            text = _clean(event.data.get("text"), MAX_SPEECH)
            if not text:
                continue
            said.append(text)
            if current is not None:
                pages[current].speech.append(text)
        elif event.kind == "click" and current is not None:
            element = event.data.get("element") or {}
            raw = " ".join(str(element.get("text") or element.get("aria_label") or "").split())
            # A long or number-filled name is a data row, not a button.
            if not raw or len(raw) > MAX_NAME or redact(raw) != raw:
                continue
            page = pages[current]
            index = next((i for i, e in enumerate(page.elements) if e.name == raw), None)
            if index is None:
                index = len(page.elements)
                page.elements.append(Element(raw, _clean(element.get("role"), 40) or "button"))
            clicks.append(Click(current, index, " ".join(said)[-MAX_SPEECH * 2 :]))
            said = []
    # Words after the last click belong to it.
    if said and clicks:
        clicks[-1].speech = f"{clicks[-1].speech} {' '.join(said)}".strip()[-MAX_SPEECH * 2 :]
    return Session(pages, clicks)
