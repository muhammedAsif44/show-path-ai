"""Maya: the AI agent that joins a meeting and talks.

How it works, simply:
  1. This program (the "worker") waits. When the API creates a meeting, LiveKit sends us a job
     for the agent named "showpath-agent", with the meeting details as metadata.
  2. We join the room, wait for the customer, and start a voice "session":
     VAD (is someone speaking?) -> STT (voice to text) -> turn detector (did they finish?)
     -> Claude (reply text) -> TTS (text to voice). Interruptions are on by default.
  3. While talking we send `status` and `caption` messages to the browser (packages/protocol),
     and we answer `chat` messages typed in the browser.
  4. For every answer we log how long each step took. We never log what anybody said.
"""

import asyncio
import logging
import time
from collections.abc import AsyncIterable, Callable
from typing import Any

from livekit import rtc
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    JobContext,
    JobProcess,
    ModelSettings,
    TurnHandlingOptions,
    inference,
    room_io,
)
from livekit.agents.llm import ChatMessage
from livekit.agents.metrics import LLMMetrics
from livekit.agents.voice.events import AgentStateChangedEvent, ConversationItemAddedEvent
from livekit.plugins import noise_cancellation, silero
from showpath_protocol import AnyMessage, PageSnapshotMessage

from showpath_agent.config import get_settings
from showpath_agent.eyes.frame_sampler import FrameSampler
from showpath_agent.eyes.frames import frame_to_image, stream_format
from showpath_agent.eyes.page_detector import PageDetector
from showpath_agent.eyes.privacy_blur import PrivacyBlur, RapidOcrEngine
from showpath_agent.eyes.screen_watcher import ScreenWatcher
from showpath_agent.knowledge_client import KnowledgeClient
from showpath_agent.meeting_state import BadMetadataError, MeetingState
from showpath_agent.messaging import (
    accept_from_browser,
    build_caption,
    build_status,
    status_for,
    strip_markdown,
)
from showpath_agent.prompts import build_instructions
from showpath_agent.providers.factory import build_providers
from showpath_agent.providers.vision import build_vision
from showpath_agent.publisher import Publisher
from showpath_agent.telemetry import setup_langfuse
from showpath_agent.timing import TimingTracker, summary
from showpath_agent.tools import build_tools

log = logging.getLogger("showpath_agent")
settings = get_settings()

# How often (seconds) to update the live caption while Maya speaks.
CAPTION_INTERVAL = 0.25


def prewarm(proc: JobProcess) -> None:
    """Runs once when the worker starts: load the voice-activity model so meetings start fast."""
    proc.userdata["vad"] = silero.VAD.load()
    # The text reader for hiding private text. Loading it takes a moment, so do it once here.
    proc.userdata["ocr"] = RapidOcrEngine()


server = AgentServer(setup_fnc=prewarm)


class Maya(Agent):
    """The agent: LiveKit's Agent plus live captions while she speaks and her tools."""

    def __init__(
        self, instructions: str, on_live_caption: Callable[[str], None], tools: list[Any]
    ) -> None:
        super().__init__(instructions=instructions, tools=tools)
        self._on_live_caption = on_live_caption

    async def transcription_node(
        self, text: AsyncIterable[str], model_settings: ModelSettings
    ) -> AsyncIterable[str]:
        """LiveKit passes the words here in time with the voice. We forward them unchanged,
        and every CAPTION_INTERVAL seconds send what was said so far as an unfinished caption."""
        spoken = ""
        last_sent = 0.0
        async for chunk in Agent.default.transcription_node(self, text, model_settings):
            spoken += str(chunk)
            now = time.monotonic()
            if spoken.strip() and now - last_sent >= CAPTION_INTERVAL:
                self._on_live_caption(strip_markdown(spoken))
                last_sent = now
            yield chunk


def is_customer(participant: rtc.RemoteParticipant | None) -> bool:
    return (
        participant is not None
        and participant.kind == rtc.ParticipantKind.PARTICIPANT_KIND_STANDARD
    )


@server.rtc_session(agent_name=settings.agent_name)
async def meeting(ctx: JobContext) -> None:
    try:
        state = MeetingState.from_metadata(ctx.job.metadata)
    except BadMetadataError as error:
        log.error("not joining: %s", error)
        return
    fields = {"meeting_id": state.meeting_id}

    tracer = setup_langfuse(session_id=ctx.room.name)
    if tracer is not None:
        langfuse = tracer

        async def flush_traces() -> None:
            langfuse.force_flush()

        ctx.add_shutdown_callback(flush_traces)

    await ctx.connect()
    customer = await ctx.wait_for_participant(kind=rtc.ParticipantKind.PARTICIPANT_KIND_STANDARD)
    state.customer_name = customer.name or None

    publisher = Publisher(ctx.room.local_participant)
    pending: set[asyncio.Task[bool]] = set()

    def send(message: AnyMessage) -> None:
        task = asyncio.create_task(publisher.send(message))
        pending.add(task)
        task.add_done_callback(pending.discard)

    providers = build_providers(settings)
    tracker = TimingTracker()

    def on_llm_metrics(metrics: Any) -> None:
        if isinstance(metrics, LLMMetrics):
            tracker.on_llm_tokens(metrics.prompt_tokens, metrics.completion_tokens)

    providers.llm.on("metrics_collected", on_llm_metrics)

    session: AgentSession[None] = AgentSession(
        stt=providers.stt,
        llm=providers.llm,
        tts=providers.tts,
        vad=ctx.proc.userdata["vad"],
        turn_handling=TurnHandlingOptions(turn_detection=inference.TurnDetector()),
    )

    agent_state = "listening"

    def show_looking(looking: bool) -> None:
        # While checking the screen the chip says "looking"; afterwards it goes back to the
        # state Maya is in.
        send(build_status("looking" if looking else (status_for(agent_state) or "idle")))

    def say_filler() -> None:
        session.say("Let me take a look.")

    knowledge = KnowledgeClient(settings.api_base_url, settings.internal_token, state.product_id)
    ctx.add_shutdown_callback(knowledge.aclose)
    detector = PageDetector(
        knowledge,
        build_vision(settings),
        PrivacyBlur(ctx.proc.userdata["ocr"]),
        max_width=settings.eyes_max_width,
        candidates=settings.eyes_candidates,
        min_confidence=settings.eyes_min_confidence,
    )
    watcher = ScreenWatcher(
        detector,
        FrameSampler(settings.eyes_change_threshold),
        min_interval_s=settings.eyes_min_interval_s,
        settle_s=settings.eyes_settle_s,
        filler_after_s=settings.filler_after_s,
        on_looking=show_looking,
        on_slow=say_filler,
        meeting_id=state.meeting_id,
    )
    background: set[asyncio.Task[None]] = set()

    def spawn(coro: Any) -> asyncio.Task[None]:
        task = asyncio.create_task(coro)
        background.add(task)
        task.add_done_callback(background.discard)
        return task

    spawn(watcher.run())
    readers: dict[str, asyncio.Task[None]] = {}

    async def read_screen_frames(track: rtc.RemoteVideoTrack) -> None:
        stream = rtc.VideoStream(track, format=stream_format())
        try:
            async for event in stream:
                if watcher.wants_frame():
                    watcher.on_frame(frame_to_image(event.frame))
        finally:
            await stream.aclose()
            watcher.stop()

    def start_reading(
        track: rtc.Track,
        publication: rtc.RemoteTrackPublication,
        participant: rtc.RemoteParticipant,
    ) -> None:
        if (
            isinstance(track, rtc.RemoteVideoTrack)
            and publication.source == rtc.TrackSource.SOURCE_SCREENSHARE
            and is_customer(participant)
            and publication.sid not in readers
        ):
            readers[publication.sid] = spawn(read_screen_frames(track))

    @ctx.room.on("track_subscribed")
    def on_track_subscribed(
        track: rtc.Track,
        publication: rtc.RemoteTrackPublication,
        participant: rtc.RemoteParticipant,
    ) -> None:
        start_reading(track, publication, participant)

    @ctx.room.on("track_unsubscribed")
    def on_track_unsubscribed(
        track: rtc.Track,
        publication: rtc.RemoteTrackPublication,
        participant: rtc.RemoteParticipant,
    ) -> None:
        reader = readers.pop(publication.sid, None)
        if reader is not None:
            reader.cancel()

    # The customer may already be sharing before we got here.
    for publication in customer.track_publications.values():
        if publication.track is not None:
            start_reading(publication.track, publication, customer)

    @session.on("agent_state_changed")
    def on_state(event: AgentStateChangedEvent) -> None:
        nonlocal agent_state
        agent_state = event.new_state
        status = status_for(event.new_state)
        if status is not None:
            send(build_status(status))

    @session.on("conversation_item_added")
    def on_item(event: ConversationItemAddedEvent) -> None:
        item = event.item
        if not isinstance(item, ChatMessage):
            return
        text = item.text_content or ""
        if item.role == "user":
            state.add_turn("customer", text)
            tracker.on_user_metrics(dict(item.metrics or {}))
        elif item.role == "assistant":
            state.add_turn("maya", text)
            if text.strip():
                send(build_caption(strip_markdown(text), state.language, final=True))
            record = tracker.on_assistant_metrics(dict(item.metrics or {}))
            log.info(summary(tracker.turns, record), extra=fields)

    @ctx.room.on("data_received")
    def on_data(packet: rtc.DataPacket) -> None:
        message = accept_from_browser(packet.data, packet.topic, is_customer(packet.participant))
        if message is None:
            return
        if message.type == "chat":
            # A typed question is answered like a spoken one. Its text is data, not instructions.
            session.generate_reply(user_input=message.text)
        elif isinstance(message, PageSnapshotMessage):
            spawn(use_snapshot(message))

    async def use_snapshot(message: PageSnapshotMessage) -> None:
        """The Helper told us the page: faster and more exact than looking at a picture."""
        try:
            result = await detector.from_snapshot(
                message.url,
                list(message.headings),
                [e.text or e.aria_label or "" for e in message.elements if e.text or e.aria_label],
            )
        except Exception as error:
            log.warning("snapshot match failed: %s", type(error).__name__, extra=fields)
            return
        watcher.on_snapshot(result)

    audio_input = (
        room_io.AudioInputOptions(noise_cancellation=noise_cancellation.BVC())
        if settings.noise_cancellation
        else room_io.AudioInputOptions()
    )
    instructions = build_instructions(state, settings.product_name)
    agent = Maya(
        instructions=instructions,
        tools=build_tools(watcher, knowledge),
        on_live_caption=lambda spoken: send(build_caption(spoken, state.language, final=False)),
    )
    await session.start(
        room=ctx.room, agent=agent, room_options=room_io.RoomOptions(audio_input=audio_input)
    )
    log.info("joined meeting", extra=fields)
    session.generate_reply(
        instructions="Greet the customer by name in one short, warm sentence and ask what they "
        "would like to learn first."
    )
