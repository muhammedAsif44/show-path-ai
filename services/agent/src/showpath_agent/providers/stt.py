"""Ears: speech to text. Reads DEEPGRAM_API_KEY from the environment."""

from typing import Any

from livekit.agents import stt
from livekit.plugins import deepgram

from showpath_agent.config import Settings


def build_deepgram(settings: Settings) -> stt.STT[Any]:
    return deepgram.STT(model=settings.stt_model, language=settings.stt_language)
