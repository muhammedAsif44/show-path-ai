"""PrivacyBlur: cover private text with solid boxes BEFORE a picture goes to any AI.

Steps: OCR reads every line of text and where it is. We find private pieces (emails, anything with
a digit such as numbers, money, phone numbers, dates and ID codes, and long code-like words) and
paint solid black boxes over them. If OCR fails, we return nothing, so an unblurred picture is
never sent ("fail closed").

Limits (be honest): OCR can miss text (tiny, stylised, rotated). Boxes inside a line are placed
by character position, so they are slightly padded. Names and addresses without digits are NOT
hidden. Dates are hidden because they contain digits.
"""

import re
from dataclasses import dataclass
from typing import Any, Protocol

from PIL import Image, ImageDraw

# Each pattern finds one kind of private text inside a line.
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
HAS_DIGIT = re.compile(r"\S*\d\S*")
LONG_CODE = re.compile(r"\b[A-Za-z0-9_-]{16,}\b")
PATTERNS = (EMAIL, HAS_DIGIT, LONG_CODE)


@dataclass(frozen=True)
class OcrLine:
    text: str
    # Left, top, right, bottom in pixels.
    box: tuple[float, float, float, float]


class OcrEngine(Protocol):
    def read(self, image: Image.Image) -> list[OcrLine]: ...


class OcrFailed(Exception):
    """OCR could not read the picture, so it must not be sent anywhere."""


def sensitive_spans(text: str) -> list[tuple[int, int]]:
    """Character ranges of private text in one line, merged when they touch."""
    spans = sorted(m.span() for pattern in PATTERNS for m in pattern.finditer(text))
    merged: list[tuple[int, int]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


class PrivacyBlur:
    def __init__(self, ocr: OcrEngine) -> None:
        self._ocr = ocr

    def apply(self, image: Image.Image) -> tuple[Image.Image, int]:
        """A blurred copy of the picture and how many boxes were painted. The original is untouched.

        Raises OcrFailed if the text could not be read."""
        try:
            lines = self._ocr.read(image)
        except Exception as error:
            raise OcrFailed(type(error).__name__) from None
        out = image.convert("RGB")
        draw = ImageDraw.Draw(out)
        boxes = 0
        for line in lines:
            if not line.text:
                continue
            left, top, right, bottom = line.box
            char_width = (right - left) / max(len(line.text), 1)
            for start, end in sensitive_spans(line.text):
                x0 = max(left, left + (start - 1) * char_width)
                x1 = min(right, left + (end + 1) * char_width)
                draw.rectangle((x0, top, x1, bottom), fill=(0, 0, 0))
                boxes += 1
        return out, boxes


class RapidOcrEngine:
    """Free local OCR (RapidOCR on ONNX). Loaded once, because loading takes a moment."""

    def __init__(self) -> None:
        import logging

        from rapidocr import RapidOCR

        logging.getLogger("RapidOCR").setLevel(logging.WARNING)
        self._engine = RapidOCR()

    def read(self, image: Image.Image) -> list[OcrLine]:
        import numpy as np

        result: Any = self._engine(np.asarray(image.convert("RGB")))
        if result.boxes is None or result.txts is None:
            return []
        lines: list[OcrLine] = []
        for points, text in zip(result.boxes, result.txts, strict=False):
            xs = [float(p[0]) for p in points]
            ys = [float(p[1]) for p in points]
            lines.append(OcrLine(text=str(text), box=(min(xs), min(ys), max(xs), max(ys))))
        return lines
