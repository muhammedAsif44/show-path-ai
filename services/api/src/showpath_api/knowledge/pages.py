"""Which page card is the customer on? Matches by web address first, then by headings.

Deterministic and explainable (no AI): the Helper extension will send the real URL and headings.
"""

import re
from dataclasses import dataclass
from urllib.parse import urlparse

from showpath_api.models import PageCard

MIN_SCORE = 0.3


@dataclass
class PageMatch:
    page: PageCard
    score: float


def path_of(url: str) -> str:
    """'https://app.tecbooks.com/invoices/12?x=1' -> '/invoices/12'."""
    path = urlparse(url).path if "://" in url else url.split("?")[0].split("#")[0]
    return "/" + path.strip("/")


def url_score(pattern: str, path: str) -> float:
    """1.0 exact, 0.9 with placeholders (':id' or '*'), 0.5 when the pattern is a prefix."""
    pattern = "/" + pattern.strip("/")
    if pattern == path:
        return 1.0
    p_parts, u_parts = pattern.strip("/").split("/"), path.strip("/").split("/")
    if len(p_parts) == len(u_parts) and all(
        p == u or p == "*" or p.startswith(":") for p, u in zip(p_parts, u_parts, strict=True)
    ):
        return 0.9
    if pattern != "/" and path.startswith(pattern + "/"):
        return 0.5
    return 0.0


_WORD = re.compile(r"\w+")


def heading_score(page_headings: list[str], seen: list[str]) -> float:
    """Share of words in common (0..1)."""
    a = {w for h in page_headings for w in _WORD.findall(h.lower())}
    b = {w for h in seen for w in _WORD.findall(h.lower())}
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def best_page(
    pages: list[PageCard], url: str | None, headings: list[str] | None
) -> PageMatch | None:
    path = path_of(url) if url else None
    best: PageMatch | None = None
    for page in pages:
        score = 0.0
        if path:
            score += url_score(page.url_pattern, path)
        if headings:
            score += 0.5 * heading_score([page.title, *page.headings], headings)
        if best is None or score > best.score:
            best = PageMatch(page, round(score, 3))
    return best if best is not None and best.score >= MIN_SCORE else None
