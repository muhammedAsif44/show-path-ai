"""Ears: speech to text. Reads DEEPGRAM_API_KEY or GROQ_API_KEY from the environment."""

import os
from typing import Any

from livekit.agents import stt
from livekit.plugins import deepgram, groq

from showpath_agent.config import Settings
from showpath_agent.providers.errors import ProviderConfigError


def build_deepgram(settings: Settings) -> stt.STT[Any]:
    return deepgram.STT(model=settings.stt_model, language=settings.stt_language)


def build_groq(settings: Settings) -> stt.STT[Any]:
    if not os.environ.get("GROQ_API_KEY"):
        raise ProviderConfigError("GROQ_API_KEY is not set (services/agent/.env).")
    return groq.STT(
        model=settings.groq_stt_model,
        language=settings.groq_stt_language,
        detect_language=settings.groq_stt_detect_language,
    )
