"""Read a file into sections: (heading, text). Supports PDF, Word (.docx), HTML and Markdown.

A heading tells search what a part is about, so we keep it with its text.
"""

import io
import re
from dataclasses import dataclass

from bs4 import BeautifulSoup


class ParseError(ValueError):
    """The file could not be read. The message is shown to staff, so it is plain English."""


@dataclass
class Section:
    heading: str | None
    text: str


SUPPORTED = {".pdf", ".docx", ".html", ".htm", ".md", ".markdown"}


def extension_of(filename: str) -> str:
    dot = filename.rfind(".")
    return filename[dot:].lower() if dot >= 0 else ""


def parse(filename: str, data: bytes) -> list[Section]:
    ext = extension_of(filename)
    if ext == ".pdf":
        sections = _pdf(data)
    elif ext == ".docx":
        sections = _docx(data)
    elif ext in (".html", ".htm"):
        sections = _html(data.decode("utf-8", errors="replace"))
    elif ext in (".md", ".markdown"):
        sections = _markdown(data.decode("utf-8", errors="replace"))
    else:
        raise ParseError(f"File type {ext or '(none)'} is not supported")
    sections = [Section(s.heading, s.text.strip()) for s in sections if s.text.strip()]
    if not sections:
        raise ParseError("No text found in this file. If it is a scanned PDF, it needs text (OCR).")
    return sections


_MD_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")


def _markdown(text: str) -> list[Section]:
    sections: list[Section] = []
    heading: str | None = None
    lines: list[str] = []
    for line in text.splitlines():
        match = _MD_HEADING.match(line.strip())
        if match:
            sections.append(Section(heading, "\n".join(lines)))
            heading, lines = match.group(2).strip(), []
        else:
            lines.append(line)
    sections.append(Section(heading, "\n".join(lines)))
    return sections


def _html(html: str) -> list[Section]:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "header", "footer", "noscript"]):
        tag.decompose()
    sections: list[Section] = []
    heading: str | None = None
    lines: list[str] = []
    for el in soup.find_all(["h1", "h2", "h3", "h4", "p", "li", "pre", "td"]):
        text = " ".join(el.get_text(" ", strip=True).split())
        if not text:
            continue
        if el.name in ("h1", "h2", "h3", "h4"):
            sections.append(Section(heading, "\n".join(lines)))
            heading, lines = text, []
        elif el.name == "li" and el.find_parent("ol") is not None:
            number = len(el.find_previous_siblings("li")) + 1
            lines.append(f"{number}. {text}")  # keep the step number
        else:
            lines.append(text)
    sections.append(Section(heading, "\n".join(lines)))
    return sections


def _docx(data: bytes) -> list[Section]:
    import docx  # python-docx

    try:
        document = docx.Document(io.BytesIO(data))
    except Exception as error:
        raise ParseError("This Word file could not be opened") from error
    sections: list[Section] = []
    heading: str | None = None
    lines: list[str] = []
    for para in document.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style = (para.style.name if para.style is not None else "") or ""
        if style.lower().startswith("heading") or style.lower() == "title":
            sections.append(Section(heading, "\n".join(lines)))
            heading, lines = text, []
        else:
            lines.append(text)
    sections.append(Section(heading, "\n".join(lines)))
    return sections


def _pdf(data: bytes) -> list[Section]:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        pages = [page.extract_text() or "" for page in reader.pages]
    except (PdfReadError, ValueError) as error:
        raise ParseError("This PDF could not be opened") from error
    # PDFs rarely keep heading information, so each page is one section.
    return [Section(f"Page {i}", text) for i, text in enumerate(pages, start=1)]
