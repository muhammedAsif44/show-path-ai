"""Split sections into chunks of about 500-800 tokens for search.

Why: a whole manual mixes many topics, so its "meaning numbers" would be a blur. Small parts
let search return exactly the paragraph that answers the question.
Rules: never cross a heading, keep numbered steps together, cut long text at sentence ends.
Token counts are approximate (about 4 characters per token), which is fine for sizing.
"""

import re
from dataclasses import dataclass

from showpath_api.knowledge.parsing import Section

CHARS_PER_TOKEN = 4
TARGET_TOKENS = 650
MAX_TOKENS = 800

_STEP = re.compile(r"^\s*(\d+[.)]|step\s+\d+[:.)]?)\s+", re.IGNORECASE)
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


@dataclass
class ChunkDraft:
    heading: str | None
    text: str
    position: int


def approx_tokens(text: str) -> int:
    return max(1, len(text) // CHARS_PER_TOKEN)


def _blocks(text: str) -> list[str]:
    """Paragraphs, with a run of numbered steps kept as one block."""
    blocks: list[str] = []
    steps: list[str] = []
    for paragraph in re.split(r"\n\s*\n", text):
        for line in paragraph.splitlines() or [paragraph]:
            line = line.strip()
            if not line:
                continue
            if _STEP.match(line):
                steps.append(line)
                continue
            if steps:
                blocks.append("\n".join(steps))
                steps = []
            blocks.append(line)
    if steps:
        blocks.append("\n".join(steps))
    return blocks


def _split_long(block: str) -> list[str]:
    """Cut a block that is too big at sentence ends (or hard, if one sentence is huge)."""
    limit = MAX_TOKENS * CHARS_PER_TOKEN
    parts: list[str] = []
    current = ""
    for sentence in _SENTENCE_END.split(block):
        while len(sentence) > limit:
            parts.append(sentence[:limit])
            sentence = sentence[limit:]
        if current and len(current) + 1 + len(sentence) > limit:
            parts.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        parts.append(current)
    return parts


def _chunk_section(section: Section) -> list[str]:
    """Texts of the chunks for one section (never crosses a heading)."""
    target = TARGET_TOKENS * CHARS_PER_TOKEN
    limit = MAX_TOKENS * CHARS_PER_TOKEN
    texts: list[str] = []
    current: list[str] = []
    size = 0
    for block in _blocks(section.text):
        for piece in _split_long(block) if len(block) > limit else [block]:
            if current and size + len(piece) > limit:
                texts.append("\n".join(current))
                current, size = [], 0
            current.append(piece)
            size += len(piece) + 1
            if size >= target:
                texts.append("\n".join(current))
                current, size = [], 0
    if current:
        texts.append("\n".join(current))
    return texts


def chunk_sections(sections: list[Section]) -> list[ChunkDraft]:
    drafts: list[ChunkDraft] = []
    for section in sections:
        for text in _chunk_section(section):
            drafts.append(ChunkDraft(section.heading, text, len(drafts)))
    return drafts
