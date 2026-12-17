"""Turn a team member's voice into text, only while they are in the meeting.

Maya's own ears (the AgentSession) listen only to the customer. A team member's microphone gets
this small, separate listener: its text becomes staff captions, transcript lines, and lets
"Maya, please continue" hand the meeting back. It uses the same STT provider as the meeting
(extra STT minutes, only while staff are present). Audio is never saved.

LiveKit names used (checked in livekit-agents 1.9.1 / livekit rtc):
- rtc.AudioStream(track, sample_rate=..., num_channels=1)  -> async iterator of frame events
- stt.STT.capabilities.streaming; stt.StreamAdapter(stt=..., vad=...) for non-streaming STT
- STT.stream() -> RecognizeStream: push_frame(), end_input(), async iteration of SpeechEvent
- SpeechEventType.FINAL_TRANSCRIPT, event.alternatives[0].text
"""

import asyncio
import contextlib
import logging
from collections.abc import Callable
from typing import Any

from livekit import rtc
from livekit.agents import stt as lk_stt

log = logging.getLogger("showpath_agent")
SAMPLE_RATE = 16000


def streaming_stt(provider: lk_stt.STT[Any], vad: Any) -> lk_stt.STT[Any]:
    """A provider that can listen continuously (wraps one that only reads finished clips)."""
    if provider.capabilities.streaming:
        return provider
    return lk_stt.StreamAdapter(stt=provider, vad=vad)


async def listen(
    track: rtc.RemoteAudioTrack,
    provider: lk_stt.STT[Any],
    on_text: Callable[[str], None],
) -> None:
    """Runs until cancelled (the team member left or muted the track)."""
    audio = rtc.AudioStream(track, sample_rate=SAMPLE_RATE, num_channels=1)
    stream = provider.stream()

    async def push() -> None:
        async for event in audio:
            stream.push_frame(event.frame)
        stream.end_input()

    pusher = asyncio.create_task(push())
    try:
        async for event in stream:
            if event.type == lk_stt.SpeechEventType.FINAL_TRANSCRIPT and event.alternatives:
                text = event.alternatives[0].text.strip()
                if text:
                    on_text(text)
    except Exception as error:  # a listener problem never stops the meeting
        log.warning("staff listener stopped: %s", type(error).__name__)
    finally:
        pusher.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await pusher
        await stream.aclose()
        await audio.aclose()
