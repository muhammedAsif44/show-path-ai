import asyncio
from typing import Any

from PIL import Image

from showpath_agent.teach import TeachRecorder


async def test_one_screenshot_per_new_page_and_order_is_kept() -> None:
    sent: list[tuple[str, dict[str, Any], bool]] = []

    async def send(kind: str, data: dict[str, Any], screenshot: str | None) -> None:
        sent.append((kind, data, screenshot is not None))

    recorder = TeachRecorder(send, lambda: Image.new("RGB", (40, 20)), screenshot_wait_s=0)
    task = asyncio.create_task(recorder.run())
    recorder.add("snapshot", {"url": "http://x/bookings"})
    recorder.add("speech", {"text": "Open a booking"})
    recorder.add("snapshot", {"url": "http://x/bookings?page=2"})
    await recorder.drain()
    task.cancel()
    assert [(kind, shot) for kind, _, shot in sent] == [
        ("snapshot", True),
        ("speech", False),
        ("snapshot", False),
    ]
