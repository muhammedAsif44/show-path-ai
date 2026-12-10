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
from showpath_protocol import AnyMessage

from showpath_agent.config import get_settings
from showpath_agent.meeting_state import BadMetadataError, MeetingState
from showpath_agent.messaging import (
    accept_from_browser,
    build_caption,
    build_status,
    status_for,
)
from showpath_agent.prompts import build_instructions, load_facts
from showpath_agent.providers.factory import build_providers
from showpath_agent.publisher import Publisher
from showpath_agent.telemetry import setup_langfuse
from showpath_agent.timing import TimingTracker, summary

log = logging.getLogger("showpath_agent")
settings = get_settings()

# How often (seconds) to update the live caption while Maya speaks.
CAPTION_INTERVAL = 0.25


def prewarm(proc: JobProcess) -> None:
    """Runs once when the worker starts: load the voice-activity model so meetings start fast."""
    proc.userdata["vad"] = silero.VAD.load()


server = AgentServer(setup_fnc=prewarm)


class Maya(Agent):
    """The agent. Only addition to LiveKit's Agent: live captions while she speaks."""

    def __init__(self, instructions: str, on_live_caption: Callable[[str], None]) -> None:
        super().__init__(instructions=instructions)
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
                self._on_live_caption(spoken.strip())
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

    @session.on("agent_state_changed")
    def on_state(event: AgentStateChangedEvent) -> None:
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
                send(build_caption(text.strip(), state.language, final=True))
            record = tracker.on_assistant_metrics(dict(item.metrics or {}))
            log.info(summary(tracker.turns, record), extra=fields)

    @ctx.room.on("data_received")
    def on_data(packet: rtc.DataPacket) -> None:
        message = accept_from_browser(packet.data, packet.topic, is_customer(packet.participant))
        if message is not None and message.type == "chat":
            # A typed question is answered like a spoken one. Its text is data, not instructions.
            session.generate_reply(user_input=message.text)

    audio_input = (
        room_io.AudioInputOptions(noise_cancellation=noise_cancellation.BVC())
        if settings.noise_cancellation
        else room_io.AudioInputOptions()
    )
    instructions = build_instructions(state, settings.product_name, load_facts())
    agent = Maya(
        instructions=instructions,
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
