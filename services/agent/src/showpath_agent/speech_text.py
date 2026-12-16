"""Make numbers speakable before the voice reads them: rupees, dates and GST numbers."""

import re
from collections.abc import AsyncIterable
from datetime import date

from showpath_agent.languages import Language

RUPEES: dict[Language, str] = {"en": "rupees", "ml": "രൂപ", "hi": "रुपये"}
MONTHS: dict[Language, list[str]] = {
    "en": "January February March April May June July August September October November December".split(),  # noqa: E501
    "ml": "ജനുവരി ഫെബ്രുവരി മാർച്ച് ഏപ്രിൽ മേയ് ജൂൺ ജൂലൈ ഓഗസ്റ്റ് സെപ്റ്റംബർ ഒക്ടോബർ നവംബർ ഡിസംബർ".split(),  # noqa: E501
    "hi": "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्तूबर नवंबर दिसंबर".split(),  # noqa: E501
}

_MONEY = re.compile(r"(?:₹|\bRs\.?|\bINR)\s*(\d[\d,]*(?:\.\d+)?)")
_DATE = re.compile(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b|\b(\d{4})-(\d{2})-(\d{2})\b")
# GSTIN: 2 digits, 5 letters, 4 digits, 1 letter, 1 character, Z, 1 character.
_GSTIN = re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]Z[0-9A-Z]\b")
_SENTENCE_END = re.compile(r"(?<=[.!?।])\s+|\n+")


def _money(match: re.Match[str], language: Language) -> str:
    number = match.group(1).replace(",", "")
    if "." in number:
        number = number.rstrip("0").rstrip(".")
    return f"{number} {RUPEES[language]}"


def _date(match: re.Match[str], language: Language) -> str:
    if match.group(1):  # Indian order: day/month/year
        day, month, year = (int(match.group(n)) for n in (1, 2, 3))
    else:
        year, month, day = (int(match.group(n)) for n in (4, 5, 6))
    try:
        date(year, month, day)
    except ValueError:
        return match.group(0)
    return f"{day} {MONTHS[language][month - 1]} {year}"


def clean_for_speech(text: str, language: Language = "en") -> str:
    text = _GSTIN.sub(lambda m: " ".join(m.group(0)), text)  # say it letter by letter
    text = _MONEY.sub(lambda m: _money(m, language), text)
    return _DATE.sub(lambda m: _date(m, language), text)


async def clean_stream(text: AsyncIterable[str], language: Language) -> AsyncIterable[str]:
    """Clean sentence by sentence: a number can arrive split over several pieces."""
    waiting = ""
    async for piece in text:
        waiting += piece
        ends = list(_SENTENCE_END.finditer(waiting))
        if ends:
            cut = ends[-1].end()
            yield clean_for_speech(waiting[:cut], language)
            waiting = waiting[cut:]
    if waiting:
        yield clean_for_speech(waiting, language)
