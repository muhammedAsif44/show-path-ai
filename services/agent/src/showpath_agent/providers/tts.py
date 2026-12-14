"""Mouth: text to speech. Reads CARTESIA_API_KEY or ELEVEN_API_KEY from the environment."""

from typing import Any

from livekit.agents import tts
from livekit.plugins import cartesia, elevenlabs

from showpath_agent.config import Settings


def build_cartesia(settings: Settings) -> tts.TTS[Any]:
    if settings.tts_voice:
        return cartesia.TTS(voice=settings.tts_voice)
    return cartesia.TTS()


def build_elevenlabs(settings: Settings) -> tts.TTS[Any]:
    options: dict[str, Any] = {}
    if settings.tts_voice:
        options["voice_id"] = settings.tts_voice
    if settings.tts_model:
        options["model"] = settings.tts_model
    return elevenlabs.TTS(**options)
