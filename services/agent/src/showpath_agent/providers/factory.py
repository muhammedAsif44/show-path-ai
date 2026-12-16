"""Picks the providers named in settings. To add a provider: write a builder, add it below."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from livekit.agents import llm, stt, tts

from showpath_agent.config import Settings
from showpath_agent.providers import llm as llm_providers
from showpath_agent.providers import stt as stt_providers
from showpath_agent.providers import tts as tts_providers

STT_BUILDERS: dict[str, Callable[[Settings], stt.STT[Any]]] = {
    "deepgram": stt_providers.build_deepgram,
    "groq": stt_providers.build_groq,
}
LLM_BUILDERS: dict[str, Callable[[Settings], llm.LLM[Any]]] = {
    "anthropic": llm_providers.build_anthropic,
    "groq": llm_providers.build_groq,
    "gemini": llm_providers.build_gemini,
}
TTS_BUILDERS: dict[str, Callable[[Settings], tts.TTS[Any]]] = {
    "cartesia": tts_providers.build_cartesia,
    "elevenlabs": tts_providers.build_elevenlabs,
}


@dataclass
class Providers:
    stt: stt.STT[Any]
    llm: llm.LLM[Any]
    tts: tts.TTS[Any]


def build_providers(settings: Settings) -> Providers:
    return Providers(
        stt=STT_BUILDERS[settings.stt_provider](settings),
        llm=LLM_BUILDERS[settings.llm_provider](settings),
        tts=TTS_BUILDERS[settings.tts_provider](settings),
    )
