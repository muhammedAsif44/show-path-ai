"""FrameSampler: remembers ONLY the newest picture and says whether the screen really changed.

How "changed" works: each picture is shrunk to a tiny grey 32x32 thumbnail (about 1000 numbers).
We compare it with the thumbnail of the last picture that counted as a change. If the average
difference is small (a blinking cursor, a clock), nothing changed. Pictures are never written to
disk: only the latest one lives in memory.
"""

import numpy as np
from PIL import Image

THUMB_SIZE = (32, 32)


def thumbnail(image: Image.Image) -> np.ndarray:
    """A tiny grey version of the picture, as numbers 0-255."""
    small = image.convert("L").resize(THUMB_SIZE, Image.Resampling.BILINEAR)
    return np.asarray(small, dtype=np.int16)


class FrameSampler:
    def __init__(self, threshold: float) -> None:
        self._threshold = threshold
        self._reference: np.ndarray | None = None
        self._size: tuple[int, int] | None = None
        self._latest: Image.Image | None = None

    @property
    def latest(self) -> Image.Image | None:
        """The newest picture seen (not necessarily a changed one)."""
        return self._latest

    def push(self, image: Image.Image) -> bool:
        """Remember this picture as the newest. True if the screen changed since the last change."""
        self._latest = image
        thumb = thumbnail(image)
        # A new picture size means the sender switched quality (screen-share video often starts
        # small and sharpens a moment later): treat it as a change so the sharp picture is checked.
        resized = self._size is not None and image.size != self._size
        self._size = image.size
        if self._reference is None or resized:
            self._reference = thumb
            return True
        difference = float(np.abs(thumb - self._reference).mean())
        if difference >= self._threshold:
            self._reference = thumb
            return True
        return False

    def clear(self) -> None:
        """Forget everything (when sharing stops)."""
        self._reference = None
        self._size = None
        self._latest = None
