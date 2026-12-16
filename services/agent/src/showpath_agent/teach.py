"""Teach mode: an expert shows the product, the AI stays quiet and records.

No language model runs here. We only write down pages, clicks and what was said, plus one
screenshot per new page (the company's own demo data). The API turns this into drafts later.
"""

import asyncio
import base64
import io
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import urlparse

from livekit import rtc
from livekit.agents import Agent, AgentSession, JobContext
from livekit.agents.voice.events import UserInputTranscribedEvent
from PIL import Image

from showpath_agent.eyes.frames import frame_to_image, stream_format
from showpath_agent.knowledge_client import KnowledgeClient, KnowledgeError
from showpath_agent.messaging import accept_from_browser

log = logging.getLogger("showpath_agent")

SCREENSHOT_WAIT_S = 1.5  # let the new page finish drawing
FRAME_EVERY_S = 0.5
ACK_EVERY_S = 30.0
HELLO = "I am listening. Show me your product and explain it as you would to a customer."
ACK = "Got it."


def jpeg_b64(picture: Image.Image) -> str:
    small = picture.convert("RGB")
    small.thumbnail((1600, 1600))
    out = io.BytesIO()
    small.save(out, "JPEG", quality=80)
    return base64.b64encode(out.getvalue()).decode()


class TeachRecorder:
    """Sends events to the API in the order they happened."""

    def __init__(
        self,
        send_event: Callable[[str, dict[str, Any], str | None], Awaitable[None]],
        latest_picture: Callable[[], Image.Image | None],
        screenshot_wait_s: float = SCREENSHOT_WAIT_S,
    ) -> None:
        self._send = send_event
        self._latest = latest_picture
        self._wait = screenshot_wait_s
        self._seen: set[str] = set()
        self._queue: asyncio.Queue[tuple[str, dict[str, Any]]] = asyncio.Queue()
        self.failed = 0

    def add(self, kind: str, data: dict[str, Any]) -> None:
        self._queue.put_nowait((kind, data))

    async def run(self) -> None:
        while True:
            kind, data = await self._queue.get()
            try:
                await self._send(kind, data, await self._screenshot(kind, data))
            except KnowledgeError as error:
                self.failed += 1
                log.warning("teach event not saved: %s", error)
            finally:
                self._queue.task_done()

    async def _screenshot(self, kind: str, data: dict[str, Any]) -> str | None:
        path = urlparse(str(data.get("url") or "")).path
        if kind != "snapshot" or path in self._seen:
            return None
        await asyncio.sleep(self._wait)
        picture = self._latest()
        if picture is None:
            return None  # try again the next time this page is seen
        self._seen.add(path)
        return await asyncio.to_thread(jpeg_b64, picture)

    async def drain(self) -> None:
        await self._queue.join()


async def run_teach(
    ctx: JobContext,
    knowledge: KnowledgeClient,
    meeting_id: str,
    session: AgentSession[None],
) -> None:
    """Join as a quiet listener until the expert leaves."""
    latest: list[Image.Image] = []
    tasks: set[asyncio.Task[None]] = set()

    def spawn(coro: Any) -> None:
        task = asyncio.create_task(coro)
        tasks.add(task)
        task.add_done_callback(tasks.discard)

    async def send_event(kind: str, data: dict[str, Any], screenshot: str | None) -> None:
        await knowledge.teach_event(meeting_id, kind, data, screenshot)

    recorder = TeachRecorder(send_event, lambda: latest[0] if latest else None)
    spawn(recorder.run())

    async def read_screen(track: rtc.RemoteVideoTrack) -> None:
        stream = rtc.VideoStream(track, format=stream_format())
        read_at = 0.0
        try:
            async for event in stream:
                if time.monotonic() - read_at >= FRAME_EVERY_S:
                    read_at = time.monotonic()
                    latest[:] = [frame_to_image(event.frame)]
        finally:
            latest.clear()
            await stream.aclose()

    def watch(track: rtc.Track | None, publication: rtc.RemoteTrackPublication) -> None:
        if (
            isinstance(track, rtc.RemoteVideoTrack)
            and publication.source == rtc.TrackSource.SOURCE_SCREENSHARE
        ):
            spawn(read_screen(track))

    @ctx.room.on("track_subscribed")
    def on_track(
        track: rtc.Track, publication: rtc.RemoteTrackPublication, _: rtc.RemoteParticipant
    ) -> None:
        watch(track, publication)

    last_ack = 0.0

    def acknowledge() -> None:
        nonlocal last_ack
        if time.monotonic() - last_ack >= ACK_EVERY_S:
            last_ack = time.monotonic()
            session.say(ACK)

    @session.on("user_input_transcribed")
    def on_speech(event: UserInputTranscribedEvent) -> None:
        if event.is_final and event.transcript.strip():
            recorder.add("speech", {"text": event.transcript})
            acknowledge()

    @ctx.room.on("data_received")
    def on_data(packet: rtc.DataPacket) -> None:
        sender = packet.participant
        from_person = (
            sender is not None and sender.kind == rtc.ParticipantKind.PARTICIPANT_KIND_STANDARD
        )
        message = accept_from_browser(packet.data, packet.topic, from_person)
        if message is None:
            return
        if message.type == "chat":
            recorder.add("speech", {"text": message.text})
        elif message.type == "page.snapshot":
            recorder.add(
                "snapshot", message.model_dump(mode="json", include={"url", "title", "headings"})
            )
        elif message.type == "click":
            recorder.add("click", message.model_dump(mode="json", include={"element"}))

    async def finish() -> None:
        try:
            await asyncio.wait_for(recorder.drain(), timeout=20)
            await knowledge.teach_finish(meeting_id)
        except (TimeoutError, KnowledgeError) as error:
            log.warning("teach session not finished: %s", type(error).__name__)
        finally:
            # Shutdown callbacks run together, so close only after the last request.
            await knowledge.aclose()

    ctx.add_shutdown_callback(finish)
    for participant in ctx.room.remote_participants.values():
        for publication in participant.track_publications.values():
            watch(publication.track, publication)
    await session.start(room=ctx.room, agent=Agent(instructions="Listen only."))
    session.say(HELLO)
