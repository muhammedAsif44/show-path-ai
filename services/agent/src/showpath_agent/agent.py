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
  5. Human join-in (handoff.py): Maya may ask for a person from the team. A team member joins
     the SAME room with a staff token; Maya then stays quiet (captions continue) until they say
     "Maya, please continue", press the button, or leave. Maya's ears stay on the customer only.
"""

import asyncio
import logging
import time
from collections.abc import AsyncIterable, Callable
from typing import Any, Literal

from livekit import rtc
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    JobContext,
    JobProcess,
    ModelSettings,
    StopResponse,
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
    UserInputTranscribedEvent,
)
from livekit.plugins import noise_cancellation, silero
from showpath_protocol import (
    AnyMessage,
    ArrowShowMessage,
    ClickMessage,
    HelperStatusMessage,
    PageChangedMessage,
    PageSnapshotMessage,
    RatingMessage,
    StaffReleaseMessage,
    StepTarget,
)

from showpath_agent.config import get_settings
from showpath_agent.costs import UsageMeter
from showpath_agent.eyes.frame_sampler import FrameSampler
from showpath_agent.eyes.frames import frame_to_image, stream_format
from showpath_agent.eyes.page_detector import PageDetector
from showpath_agent.eyes.privacy_blur import PrivacyBlur, RapidOcrEngine
from showpath_agent.eyes.screen_watcher import ScreenWatcher
from showpath_agent.guide_engine import GuideConfig, GuideEngine, GuideOutputs
from showpath_agent.guide_reporter import GuideReporter
from showpath_agent.guide_tools import build_guide_tools
from showpath_agent.handoff import DeskOutputs, DeskState, HandoffDesk, RequestReason
from showpath_agent.knowledge_client import KnowledgeClient, KnowledgeError
from showpath_agent.languages import DETECT_TURNS, Language
from showpath_agent.languages import detect as detect_script
from showpath_agent.meeting_state import BadMetadataError, MeetingState
from showpath_agent.messaging import (
    accept_from_browser,
    accept_from_staff,
    build_caption,
    build_handoff,
    build_status,
    status_for,
    strip_markdown,
)
from showpath_agent.plan import PlanTracker
from showpath_agent.plan_tools import build_plan_tools, start_practice
from showpath_agent.presenter import Presenter, greeting_instructions
from showpath_agent.prompts import build_instructions
from showpath_agent.providers.avatar import Face
from showpath_agent.providers.factory import build_providers
from showpath_agent.providers.speech import build_speech
from showpath_agent.providers.vision import build_vision
from showpath_agent.publisher import Publisher
from showpath_agent.recap_notes import QaLog
from showpath_agent.speech_text import clean_stream
from showpath_agent.staff_listener import listen as listen_to_staff
from showpath_agent.staff_listener import streaming_stt
from showpath_agent.teach import run_teach
from showpath_agent.telemetry import setup_langfuse
from showpath_agent.timing import TimingTracker, summary
from showpath_agent.tools import build_handoff_tool, build_tools
from showpath_agent.transcript import Transcript
from showpath_agent.video_arrow import LockedOcr, VideoLocator

log = logging.getLogger("showpath_agent")
settings = get_settings()

# How often (seconds) to update the live caption while Maya speaks.
CAPTION_INTERVAL = 0.25
HISTORY_ITEMS = 12  # recent messages and tool results sent to the AI
BUSY_MESSAGE = "Sorry, I am a bit busy right now. Please ask me again in a moment."
BUSY_REPEAT_S = 20.0
POOR_FOR_S = 10.0  # the internet must stay bad this long before the face is dropped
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
        self,
        instructions: str,
        on_live_caption: Callable[[str], None],
        tools: list[Any],
        language: Language = "en",
        hold_reply: Callable[[str], bool] = lambda _text: False,
        **options: Any,  # stt, tts, chat_ctx when the language changes mid-meeting
    ) -> None:
        super().__init__(instructions=instructions, tools=tools, **options)
        self._on_live_caption = on_live_caption
        self._language: Language = language
        self._hold_reply = hold_reply

    async def on_user_turn_completed(
        self, turn_ctx: llm.ChatContext, new_message: llm.ChatMessage
    ) -> None:
        """The customer finished speaking. A team member is talking, or this line asked for a
        person (the handoff rules): then Maya must not answer it herself."""
        if self._hold_reply(new_message.text_content or ""):
            raise StopResponse()

    def tts_node(
        self, text: AsyncIterable[str], model_settings: ModelSettings
    ) -> AsyncIterable[rtc.AudioFrame]:
        """Make rupees, dates and GST numbers speakable before the voice reads them."""
        return Agent.default.tts_node(self, clean_stream(text, self._language), model_settings)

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


# Set on staff tokens by services/api (livekit.py STAFF_ATTRIBUTE).
STAFF_ATTRIBUTE = "showpath.role"


def is_staff(participant: rtc.RemoteParticipant | None) -> bool:
    return participant is not None and participant.attributes.get(STAFF_ATTRIBUTE) == "staff"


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

    def is_customer(participant: rtc.RemoteParticipant | None) -> bool:
        return participant is not None and participant.identity == customer.identity

    publisher = Publisher(ctx.room.local_participant)
    pending: set[asyncio.Task[bool]] = set()

    knowledge = KnowledgeClient(settings.api_base_url, settings.internal_token, state.product_id)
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

    meeting_settings = (
        settings.model_copy(update={"tts_voice": presenter.voice}) if presenter.voice else settings
    )
    providers = build_providers(meeting_settings)
    detect = settings.auto_detect_language and state.language == "en"
    providers.stt, providers.tts = build_speech(meeting_settings, state.language, detect)
    meter = UsageMeter()

    def count_usage(provider: Any) -> None:
        provider.on("metrics_collected", meter.on_metrics)

    for provider in (providers.stt, providers.llm, providers.tts):
        count_usage(provider)

    qa_log = QaLog()  # questions and short answers for the recap email and Insights
    rating_tasks: list[asyncio.Task[None]] = []  # a rating being saved when the customer leaves

    async def send_lines(lines: list[dict[str, object]]) -> None:
        await knowledge.save_transcript(state.meeting_id, lines)

    transcript = Transcript(send_lines)  # the text of the meeting (API keeps it N days)
    customer_name = state.customer_name or "Customer"

    async def finish() -> None:
        face_stopped()
        await asyncio.gather(*rating_tasks, return_exceptions=True)  # let the rating finish
        await transcript.flush()
        usage = meter.totals()
        log.info("meeting usage: %s", usage, extra=fields)
        try:
            await knowledge.save_usage(state.meeting_id, usage)
        except KnowledgeError as error:
            log.warning("usage not saved: %s", error, extra=fields)
        try:  # marks the meeting ended; the API then sends the recap email
            await knowledge.end_meeting(state.meeting_id, qa_log.payload())
        except KnowledgeError as error:
            log.warning("meeting end not saved: %s", error, extra=fields)
        finally:
            await knowledge.aclose()  # after the last request

    def face_stopped() -> None:
        meter.avatar_stopped()

    ctx.add_shutdown_callback(finish)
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
        if not desk.quiet:  # a team member is talking: the guide stays silent
            session.say(words)

    def guide_notify(note: str) -> None:
        # A note is for Maya, not for the customer: she says it in her own words.
        if not desk.quiet:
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
            finished=lambda key, practice: task_finished(key, practice),
        ),
        GuideConfig(
            match_threshold=settings.guide_match_threshold,
            optional_wait_s=settings.guide_optional_wait_s,
            missing_wait_s=settings.guide_missing_wait_s,
            settle_s=settings.guide_settle_s,
            wrong_page_confirm_s=settings.guide_wrong_page_confirm_s,
            note_gap_s=settings.guide_note_gap_s,
            video_retry_s=settings.guide_video_retry_s,
            practice_hint_s=settings.practice_hint_s,
            practice_wrong_page_hint_s=settings.practice_wrong_page_hint_s,
            silence_help_s=settings.silence_help_s,
            wrong_clicks_help=settings.wrong_clicks_help,
        ),
        clock=time.monotonic,
    )

    plan = PlanTracker()

    def make_instructions() -> str:
        return build_instructions(state, settings.product_name, presenter, plan.summary())

    async def show_plan() -> None:
        """Send the checklist to the Plan tab and tell the AI where the plan stands."""
        if plan.items:
            send(plan.message())
        try:
            await session.current_agent.update_instructions(make_instructions())
        except RuntimeError:
            pass  # the agent is not running yet; make_agent() reads the plan later

    async def load_plan() -> None:
        try:
            plan.update_from(await knowledge.meeting_plan(state.meeting_id))
        except KnowledgeError as error:
            log.warning("plan not loaded: %s", error, extra=fields)
            return
        state.role = plan.role or state.role
        await show_plan()

    async def save_state(item_id: str, item_state: str) -> str:
        return await knowledge.save_progress(state.meeting_id, item_id, item_state)

    def say_or_tell(words: str, note: str) -> None:
        # English: exact words. Other languages: the AI translates the note.
        if desk.quiet:
            return
        speak(words, note)

    def speak(words: str, note: str) -> None:
        """Always speaks (the handoff desk uses it even while a team member is present)."""
        if state.language == "en":
            session.say(words)
        else:
            session.generate_reply(instructions=note)

    async def after_task(key: str, practice: bool) -> None:
        try:
            await plan.mark(key, "done" if practice else "taught", save_state)
        except KnowledgeError as error:
            log.warning("progress not saved: %s", error, extra=fields)
        await show_plan()
        if practice:
            return
        result = await start_practice(engine, knowledge, key, state.language)
        if engine.practising:
            say_or_tell(
                "Well done. Now try it yourself. I will watch, and help if you get stuck.",
                "TRY_IT: the guided task is finished. Say 'Now try it yourself' and that you will "
                "watch and help if they get stuck. One or two short sentences.",
            )
        else:
            log.info("no practice: %s", result, extra=fields)
            session.generate_reply(
                instructions="TASK_DONE: the customer finished the task. Congratulate them in one "
                "short sentence and offer the next task of their plan."
            )

    def task_finished(key: str, practice: bool) -> bool:
        """A task ended. Plan tasks: save progress, then practice. True = we do the talking."""
        if plan.item_for(key) is None:
            return False
        spawn(after_task(key, practice))
        return True

    async def load_page_titles() -> None:
        """Page ids -> titles, so "the customer is on Reports" can be said in words."""
        try:
            pages = await knowledge.list_pages(30)  # every page: names and menu paths
        except Exception as error:  # the guide still works, it only names pages by id
            log.warning("could not load page titles: %s", type(error).__name__, extra=fields)
            return
        engine.set_page_titles({str(p["key"]): str(p.get("title", p["key"])) for p in pages})
        engine.set_page_menus({str(p["key"]): list(p.get("menu_path") or []) for p in pages})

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
        if not desk.quiet and time.monotonic() - last_busy > BUSY_REPEAT_S:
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
            qa_log.customer(text, watcher.current.page_id if watcher.sharing else None)
            tracker.on_user_metrics(dict(item.metrics or {}))
        elif item.role == "assistant":
            state.add_turn("maya", text)
            qa_log.presenter(text)
            if text.strip():
                send(build_caption(strip_markdown(text), state.language, final=True))
                transcript.add("presenter", presenter.name or "Maya", strip_markdown(text))
                desk.on_presenter_reply(text, last_customer_line())
            record = tracker.on_assistant_metrics(dict(item.metrics or {}))
            log.info(summary(tracker.turns, record), extra=fields)

    @ctx.room.on("data_received")
    def on_data(packet: rtc.DataPacket) -> None:
        if is_staff(packet.participant):
            if accept_from_staff(packet.data, packet.topic) is not None:
                desk.release()  # the "Let Maya continue" button
            return
        message = accept_from_browser(packet.data, packet.topic, is_customer(packet.participant))
        if message is None or isinstance(message, StaffReleaseMessage):
            return
        if isinstance(message, RatingMessage):
            rating_tasks.append(spawn(save_rating(message)))
            return
        if message.type == "chat":
            # A typed question is answered like a spoken one. Its text is data, not instructions.
            transcript.add("customer", customer_name, message.text)
            if desk.staff:
                send(build_caption(message.text, state.language, True, "customer"))
            if not desk.quiet and not desk.on_customer_text(message.text):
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

    # ---- Human join-in (handoff): rules, quiet mode, team member in the room ----
    def last_customer_line() -> str:
        for turn in reversed(state.recent_turns):
            if turn.speaker == "customer":
                return turn.text
        return ""

    async def ask_api(reason: RequestReason, last_question: str) -> None:
        recent = [
            {"speaker": "customer" if t.speaker == "customer" else "presenter", "text": t.text}
            for t in state.recent_turns
        ]
        # A typed line that called for a person never reached the AI, so add it here.
        if last_question and (not recent or recent[-1]["text"] != last_question):
            recent.append({"speaker": "customer", "text": last_question})
        page = watcher.current.page_id if watcher.sharing else None
        try:
            await knowledge.create_handoff(state.meeting_id, reason, last_question, page, recent)
        except KnowledgeError as error:
            log.warning("handoff not saved: %s", error, extra=fields)

    async def save_rating(message: RatingMessage) -> None:
        """The customer rated the meeting just before leaving (1 to 5 stars)."""
        try:
            await knowledge.save_rating(state.meeting_id, message.stars, message.comment or "")
        except KnowledgeError as error:
            log.warning("rating not saved: %s", error, extra=fields)

    async def tell_api(handoff_state: str, identity: str | None) -> None:
        try:
            await knowledge.handoff_state(state.meeting_id, handoff_state, identity)
        except KnowledgeError as error:
            log.warning("handoff state not saved: %s", error, extra=fields)

    def send_desk_state(desk_state: DeskState, staff_name: str | None) -> None:
        if desk_state != "none":
            send(build_handoff(desk_state, staff_name))

    def stop_talking() -> None:
        session.interrupt()

    def request_person(reason: RequestReason, question: str) -> None:
        spawn(ask_api(reason, question))

    def report_state(desk_state: Literal["joined", "ended"], identity: str | None) -> None:
        spawn(tell_api(desk_state, identity))

    desk = HandoffDesk(
        DeskOutputs(
            speak=lambda words, note: speak(words, note),
            send_state=send_desk_state,
            request=request_person,
            report=report_state,
            interrupt=stop_talking,
        )
    )

    def hold_reply(text: str) -> bool:
        """Before Maya answers a spoken line: quiet while staff talk, or a person was asked for."""
        return desk.quiet or desk.on_customer_text(text)

    audio_input = (
        room_io.AudioInputOptions(noise_cancellation=noise_cancellation.BVC())
        if settings.noise_cancellation
        else room_io.AudioInputOptions()
    )
    tools = [
        *build_tools(watcher, knowledge),
        *build_guide_tools(engine, knowledge, watcher, state, locator),
        *build_plan_tools(engine, knowledge, state, plan, show_plan),
        build_handoff_tool(lambda: desk.request("ai_tool", last_customer_line(), announce=False)),
    ]

    def make_agent(**options: Any) -> Maya:
        return Maya(
            instructions=make_instructions(),
            tools=tools,
            on_live_caption=lambda spoken: send(build_caption(spoken, state.language, final=False)),
            language=state.language,
            hold_reply=hold_reply,
            **options,
        )

    agent = make_agent()
    await session.start(
        room=ctx.room,
        agent=agent,
        # Maya listens to the customer only; a team member's voice gets its own listener.
        room_options=room_io.RoomOptions(
            audio_input=audio_input, participant_identity=customer.identity
        ),
    )
    spawn(transcript.run())

    spawn(load_plan())
    face = Face(session, meter.avatar_started, meter.avatar_stopped)

    def drop_face(reason: str) -> None:
        log.info("voice only: %s", reason, extra=fields)
        spawn(face.stop())

    async def drop_if_still_poor(participant: rtc.Participant) -> None:
        """One bad moment is normal (for example when screen sharing starts): wait first."""
        await asyncio.sleep(POOR_FOR_S)
        if participant.connection_quality in (
            rtc.ConnectionQuality.QUALITY_POOR,
            rtc.ConnectionQuality.QUALITY_LOST,
        ):
            face.blocked = True
            if face.identity:
                drop_face("poor internet")

    @ctx.room.on("connection_quality_changed")
    def on_quality(participant: rtc.Participant, quality: rtc.ConnectionQuality) -> None:
        if participant.identity == customer.identity and quality in (
            rtc.ConnectionQuality.QUALITY_POOR,
            rtc.ConnectionQuality.QUALITY_LOST,
        ):
            spawn(drop_if_still_poor(participant))

    staff_ears: dict[str, asyncio.Task[None]] = {}
    staff_stt = streaming_stt(providers.stt, ctx.proc.userdata["vad"])

    def on_staff_text(identity: str, name: str, text: str) -> None:
        send(build_caption(text, state.language, True, "staff"))
        transcript.add("staff", name, text)
        desk.on_staff_text(identity, text)

    def staff_arrived(participant: rtc.RemoteParticipant) -> None:
        if not is_staff(participant) or participant.identity in desk.staff:
            return
        log.info("a team member joined", extra=fields)
        desk.on_staff_joined(participant.identity, participant.name or "A teammate")
        for publication in participant.track_publications.values():
            if publication.track is not None:
                hear_staff(publication.track, publication, participant)

    def hear_staff(
        track: rtc.Track,
        publication: rtc.RemoteTrackPublication,
        participant: rtc.RemoteParticipant,
    ) -> None:
        if (
            isinstance(track, rtc.RemoteAudioTrack)
            and publication.source == rtc.TrackSource.SOURCE_MICROPHONE
            and is_staff(participant)
            and participant.identity not in staff_ears
        ):
            identity, name = participant.identity, participant.name or "Support"
            staff_ears[identity] = spawn(
                listen_to_staff(track, staff_stt, lambda text: on_staff_text(identity, name, text))
            )

    @ctx.room.on("participant_connected")
    def on_joined(participant: rtc.RemoteParticipant) -> None:
        staff_arrived(participant)

    @ctx.room.on("track_subscribed")
    def on_staff_track(
        track: rtc.Track,
        publication: rtc.RemoteTrackPublication,
        participant: rtc.RemoteParticipant,
    ) -> None:
        staff_arrived(participant)
        hear_staff(track, publication, participant)

    @ctx.room.on("participant_disconnected")
    def on_left(participant: rtc.RemoteParticipant) -> None:
        if participant.identity == face.identity:
            drop_face("the avatar left")
        ear = staff_ears.pop(participant.identity, None)
        if ear is not None:
            ear.cancel()
        if participant.identity in desk.staff:
            log.info("a team member left", extra=fields)
            desk.on_staff_left(participant.identity)

    turns = 0

    @session.on("user_input_transcribed")
    def on_transcript(event: UserInputTranscribedEvent) -> None:
        nonlocal turns
        if event.is_final:
            engine.customer_spoke()
            transcript.add("customer", customer_name, event.transcript)
            if desk.staff:  # the team member follows the customer in captions too
                send(build_caption(event.transcript, state.language, True, "customer"))
        if not detect or not event.is_final or turns >= DETECT_TURNS:
            return
        turns += 1
        language = detect_script(event.transcript)
        if language is None or language == state.language:
            return
        turns = DETECT_TURNS
        state.language = language
        new_stt, new_tts = build_speech(meeting_settings, language)
        count_usage(new_stt)
        count_usage(new_tts)
        log.info("language is now %s", language, extra=fields)
        session.update_agent(make_agent(stt=new_stt, tts=new_tts, chat_ctx=agent.chat_ctx))

    await face.start(presenter.avatar, presenter.avatar_id, ctx.room)
    log.info("joined meeting", extra=fields)
    try:  # shows the meeting on the admin Live meetings page
        await knowledge.meeting_live(state.meeting_id)
    except KnowledgeError as error:
        log.warning("meeting not marked live: %s", error, extra=fields)
    session.generate_reply(instructions=greeting_instructions(presenter))
