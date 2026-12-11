"""Turn a LiveKit video frame into a Pillow picture (in memory only)."""

from livekit import rtc
from PIL import Image


def stream_format() -> "rtc.VideoBufferType.ValueType":
    """Ask LiveKit for plain RGBA pixels, which Pillow can read directly."""
    return rtc.VideoBufferType.RGBA


def frame_to_image(frame: rtc.VideoFrame) -> Image.Image:
    """The frame must be RGBA (see stream_format). The copy lives only in memory."""
    return Image.frombytes("RGBA", (frame.width, frame.height), bytes(frame.data)).convert("RGB")
