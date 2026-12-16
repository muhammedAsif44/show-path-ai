"""Which language the customer speaks: en, ml (Malayalam) or hi (Hindi).

The join page decides first. In an English meeting, the first sentences can switch it: Malayalam
and Hindi use their own letters, so we can tell them apart without any AI.
"""

from typing import Literal

Language = Literal["en", "ml", "hi"]

NAMES: dict[Language, str] = {"en": "English", "ml": "Malayalam", "hi": "Hindi"}
CODES: dict[Language, str] = {"en": "en-IN", "ml": "ml-IN", "hi": "hi-IN"}
DETECT_TURNS = 3  # only the first sentences may change the language
_BLOCKS: dict[Language, tuple[int, int]] = {"ml": (0x0D00, 0x0D7F), "hi": (0x0900, 0x097F)}


def detect(text: str) -> Language | None:
    """'ml' or 'hi' if at least half of the letters are in that script, else None."""
    letters = [c for c in text if c.isalpha() or 0x0900 <= ord(c) <= 0x0D7F]
    if len(letters) < 4:
        return None
    for language, (low, high) in _BLOCKS.items():
        if sum(low <= ord(c) <= high for c in letters) * 2 >= len(letters):
            return language
    return None
