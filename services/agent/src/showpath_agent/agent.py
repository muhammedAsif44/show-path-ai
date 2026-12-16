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
    llm,
    room_io,
)
from livekit.agents.llm import ChatMessage, LLMError
from livekit.agents.metrics import LLMMetrics
from livekit.agents.voice.events import (
    AgentStateChangedEvent,
    ConversationItemAddedEvent,
    ErrorEvent,
)
from livekit.plugins import noise_cancellation, silero
from showpath_protocol import (
    AnyMessage,
    ArrowShowMessage,
    ClickMessage,
    HelperStatusMessage,
    PageChangedMessage,
    PageSnapshotMessage,
    StepTarget,
)

from showpath_agent.config import get_settings
from showpath_agent.eyes.frame_sampler import FrameSampler
from showpath_agent.eyes.frames import frame_to_image, stream_format
from showpath_agent.eyes.page_detector import PageDetector
from showpath_agent.eyes.privacy_blur import PrivacyBlur, RapidOcrEngine
from showpath_agent.eyes.screen_watcher import ScreenWatcher
from showpath_agent.guide_engine import GuideConfig, GuideEngine, GuideOutputs
from showpath_agent.guide_reporter import GuideReporter
from showpath_agent.guide_tools import build_guide_tools
from showpath_agent.knowledge_client import KnowledgeClient, KnowledgeError
from showpath_agent.meeting_state import BadMetadataError, MeetingState
from showpath_agent.messaging import (
    accept_from_browser,
    build_caption,
    build_status,
    status_for,
    strip_markdown,
)
from showpath_agent.presenter import Presenter, greeting_instructions
from showpath_agent.prompts import build_instructions
from showpath_agent.providers.factory import build_providers
from showpath_agent.providers.vision import build_vision
from showpath_agent.publisher import Publisher
from showpath_agent.teach import run_teach
from showpath_agent.telemetry import setup_langfuse
from showpath_agent.timing import TimingTracker, summary
from showpath_agent.tools import build_tools
from showpath_agent.video_arrow import LockedOcr, VideoLocator

log = logging.getLogger("showpath_agent")
settings = get_settings()

# How often (seconds) to update the live caption while Maya speaks.
CAPTION_INTERVAL = 0.25
HISTORY_ITEMS = 12  # recent messages and tool results sent to the AI
BUSY_MESSAGE = "Sorry, I am a bit busy right now. Please ask me again in a moment."
BUSY_REPEAT_S = 20.0
# How often the GuideEngine checks its timers (missing button, wrong page, settling).
GUIDE_TICK_S = 0.5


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

    async def llm_node(
        self, chat_ctx: llm.ChatContext, tools: list[Any], model_settings: ModelSettings
    ) -> AsyncIterable[Any]:
        """Send only the recent talk to the AI: a long history costs tokens on every turn and
        hits the provider's per-minute limit."""
        recent = chat_ctx.copy().truncate(max_items=HISTORY_ITEMS)
        async for chunk in Agent.default.llm_node(self, recent, tools, model_settings):
            yield chunk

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
    fields = state.log_fields()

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

    knowledge = KnowledgeClient(settings.api_base_url, settings.internal_token, state.product_id)
    if state.mode != "teach":  # teach closes it itself, after its last request
        ctx.add_shutdown_callback(knowledge.aclose)
    try:
        presenter = Presenter.from_api(await knowledge.presenter())
    except KnowledgeError:
        log.warning("presenter settings not read, using defaults", extra=fields)
        presenter = Presenter()

    def send(message: AnyMessage) -> None:
        if isinstance(message, ArrowShowMessage) and presenter.arrow_color:
            message = message.model_copy(update={"color": presenter.arrow_color})
        task = asyncio.create_task(publisher.send(message))
        pending.add(task)
        task.add_done_callback(pending.discard)

    if state.mode == "teach":  # an expert is teaching: listen and record, never answer
        voice = build_providers(settings)
        listener: AgentSession[None] = AgentSession(
            stt=voice.stt, tts=voice.tts, vad=ctx.proc.userdata["vad"]
        )
        await run_teach(ctx, knowledge, state.meeting_id, listener)
        return

    providers = build_providers(
        settings.model_copy(update={"tts_voice": presenter.voice}) if presenter.voice else settings
    )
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
        turn_handling=TurnHandlingOptions(
            turn_detection=inference.TurnDetector(),
            endpointing={"min_delay": settings.end_of_turn_delay_s},
        ),
    )

    agent_state = "listening"

    def show_looking(looking: bool) -> None:
        # While checking the screen the chip says "looking"; afterwards it goes back to the
        # state Maya is in.
        send(build_status("looking" if looking else (status_for(agent_state) or "idle")))

    def say_filler() -> None:
        session.say("Let me take a look.")

    # One OCR engine, shared by the privacy blur and the video-arrow locator (never both at once).
    shared_ocr = LockedOcr(ctx.proc.userdata["ocr"])
    detector = PageDetector(
        knowledge,
        build_vision(settings),
        PrivacyBlur(shared_ocr),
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
        log_fields=fields,
    )
    background: set[asyncio.Task[None]] = set()

    def spawn(coro: Any) -> asyncio.Task[None]:
        task = asyncio.create_task(coro)
        background.add(task)
        task.add_done_callback(background.discard)
        return task

    spawn(watcher.run())

    # ---- GuideEngine: plain code that points, waits for the click and checks (no AI inside) ----
    reporter = GuideReporter(
        settings.api_base_url, settings.internal_token, state.product_id, state.meeting_id
    )
    ctx.add_shutdown_callback(reporter.aclose)

    def record_progress(workflow_key: str | None, step_id: str | None) -> None:
        state.active_workflow = workflow_key
        state.current_step = step_id

    def guide_say(words: str) -> None:
        session.say(words)

    def guide_notify(note: str) -> None:
        # A note is for Maya, not for the customer: she says it in her own words.
        session.generate_reply(instructions=note)

    def guide_record(kind: str, workflow: str | None, step: str | None, detail: str | None) -> None:
        spawn(reporter.event(kind, workflow, step, detail))

    locator = VideoLocator(
        shared_ocr, lambda: watcher.latest_frame, settings.guide_video_match_threshold
    )

    async def run_locate(target: StepTarget, token: int) -> None:
        """Find a button on the shared picture (the picture stays in memory, nothing is sent)."""
        try:
            match = await locator.locate(target)
        except Exception as error:  # OCR trouble means "not found", never a crash
            log.warning("video locate failed: %s", type(error).__name__, extra=fields)
            match = None
        engine.on_video_match(token, match)

    def guide_locate(target: StepTarget, token: int) -> None:
        spawn(run_locate(target, token))

    def guide_alert(workflow: str, step: str, reason: str) -> None:
        spawn(reporter.step_alert(workflow, step, reason))

    engine = GuideEngine(
        GuideOutputs(
            send=send,
            say=guide_say,
            notify=guide_notify,
            record=guide_record,
            alert=guide_alert,
            progress=record_progress,
            locate=guide_locate,
            video_ready=lambda: watcher.sharing,
        ),
        GuideConfig(
            match_threshold=settings.guide_match_threshold,
            optional_wait_s=settings.guide_optional_wait_s,
            missing_wait_s=settings.guide_missing_wait_s,
            settle_s=settings.guide_settle_s,
            wrong_page_confirm_s=settings.guide_wrong_page_confirm_s,
            note_gap_s=settings.guide_note_gap_s,
            video_retry_s=settings.guide_video_retry_s,
        ),
        clock=time.monotonic,
    )

    async def load_page_titles() -> None:
        """Page ids -> titles, so "the customer is on Reports" can be said in words."""
        try:
            pages = await knowledge.list_pages(settings.eyes_candidates)
        except Exception as error:  # the guide still works, it only names pages by id
            log.warning("could not load page titles: %s", type(error).__name__, extra=fields)
            return
        engine.set_page_titles({str(p["key"]): str(p.get("title", p["key"])) for p in pages})

    async def run_engine_clock() -> None:
        while True:  # lets waits run out: missing button, wrong page, "settling" after a click
            await asyncio.sleep(GUIDE_TICK_S)
            engine.on_tick()

    watcher.on_changed = engine.on_video_changed
    watcher.on_result = lambda result: engine.on_video_screen(result.page_id)
    spawn(load_page_titles())
    spawn(run_engine_clock())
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
        if status == "idle" and engine.waiting:
            status = "waiting_click"  # the customer is meant to click: keep saying so
        if status is not None:
            send(build_status(status))

    last_busy = 0.0

    @session.on("error")
    def on_error(event: ErrorEvent) -> None:
        """The AI could not answer (for example the free limit): say so, never stay silent."""
        nonlocal last_busy
        error = event.error
        if not isinstance(error, LLMError) or error.recoverable:
            return
        if time.monotonic() - last_busy > BUSY_REPEAT_S:
            last_busy = time.monotonic()
            session.say(BUSY_MESSAGE)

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
        elif isinstance(message, ClickMessage):
            engine.on_click(message.element)
        elif isinstance(message, PageChangedMessage):
            engine.on_page_changed()
        elif isinstance(message, HelperStatusMessage):
            engine.on_helper_status(message.installed, message.permitted, message.product_tab_found)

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
        engine.on_screen(list(message.elements), result.page_id, message.url)

    audio_input = (
        room_io.AudioInputOptions(noise_cancellation=noise_cancellation.BVC())
        if settings.noise_cancellation
        else room_io.AudioInputOptions()
    )
    instructions = build_instructions(state, settings.product_name, presenter)
    agent = Maya(
        instructions=instructions,
        tools=[
            *build_tools(watcher, knowledge),
            *build_guide_tools(engine, knowledge, watcher, state, locator),
        ],
        on_live_caption=lambda spoken: send(build_caption(spoken, state.language, final=False)),
    )
    await session.start(
        room=ctx.room, agent=agent, room_options=room_io.RoomOptions(audio_input=audio_input)
    )
    log.info("joined meeting", extra=fields)
    session.generate_reply(instructions=greeting_instructions(presenter))
