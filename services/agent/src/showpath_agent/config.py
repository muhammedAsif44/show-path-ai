"""Settings for the agent, read from environment variables (or services/agent/.env).

Our own settings start with SHOWPATH_AGENT_. Provider keys use the names each SDK expects
(LIVEKIT_URL, ANTHROPIC_API_KEY, DEEPGRAM_API_KEY, CARTESIA_API_KEY, ELEVEN_API_KEY), so they are
not listed here: the SDKs read them straight from the environment.
"""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SHOWPATH_AGENT_", env_file=".env", extra="ignore")

    env: str = "development"
    log_level: str = "INFO"
    api_base_url: str = "http://localhost:8000"

    # Must match SHOWPATH_API_LIVEKIT_AGENT_NAME in services/api, or the agent never gets meetings.
    agent_name: str = "showpath-agent"
    # Until product knowledge exists (P5), the product name comes from here.
    product_name: str = "TecBooks"

    # Ears (speech to text)
    stt_provider: Literal["deepgram"] = "deepgram"
    stt_model: str = "nova-3"
    stt_language: str = "en-US"

    # Brain (LLM)
    llm_provider: Literal["anthropic"] = "anthropic"
    llm_model: str = "claude-sonnet-5-5"
    # How hard the model thinks before answering. "low" = fastest replies, best for voice chat.
    llm_effort: Literal["low", "medium", "high"] = "low"
    llm_max_tokens: int = 2048

    # Mouth (text to speech)
    tts_provider: Literal["cartesia", "elevenlabs"] = "cartesia"
    # Empty = the provider's default voice.
    tts_voice: str = ""

    # Remove background noise and other voices from the customer's microphone.
    noise_cancellation: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
