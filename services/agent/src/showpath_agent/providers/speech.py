"""Ears and mouth for the meeting's language.

English: the providers from settings. Malayalam and Hindi: Sarvam, if SARVAM_API_KEY is set;
otherwise the normal providers, told which language to expect.
"""

import logging
import os
from typing import Any

from livekit.agents import stt, tts
from livekit.plugins import sarvam

from showpath_agent.config import Settings
from showpath_agent.languages import CODES, Language
from showpath_agent.providers.factory import STT_BUILDERS, TTS_BUILDERS

log = logging.getLogger("showpath_agent")


def build_speech(
    settings: Settings, language: Language, detect: bool = False
) -> tuple[stt.STT[Any], tts.TTS[Any]]:
    if language != "en" and os.getenv("SARVAM_API_KEY"):
        return (
            sarvam.STT(language=CODES[language]),
            sarvam.TTS(target_language_code=CODES[language]),
        )
    if language != "en":
        log.warning("SARVAM_API_KEY is not set: using the normal speech providers")
        settings = settings.model_copy(
            update={"stt_language": language, "groq_stt_language": language}
        )
    elif detect and settings.stt_provider == "groq":
        settings = settings.model_copy(update={"groq_stt_detect_language": True})
    return (
        STT_BUILDERS[settings.stt_provider](settings),
        TTS_BUILDERS[settings.tts_provider](settings),
    )
