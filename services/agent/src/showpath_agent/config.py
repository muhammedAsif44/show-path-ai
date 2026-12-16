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
    product_name: str = "Orvyn PMS"

    # Ears (speech to text)
    stt_provider: Literal["deepgram", "groq"] = "deepgram"
    stt_model: str = "nova-3"
    stt_language: str = "en-US"

    # Brain (LLM)
    llm_provider: Literal["anthropic", "groq", "gemini"] = "anthropic"
    llm_model: str = "claude-sonnet-5-5"
    # How hard the model thinks before answering. "low" = fastest replies, best for voice chat.
    llm_effort: Literal["low", "medium", "high"] = "low"
    llm_max_tokens: int = 2048

    # Groq (free tier, no Claude needed): used when stt_provider or llm_provider is "groq".
    # Key: GROQ_API_KEY. Ears default is the plugin's own default model. No default for the
    # brain because model names change: pick one with tool calling from
    # console.groq.com/docs/models.
    groq_stt_model: str = "whisper-large-v3-turbo"
    groq_stt_language: str = "en"
    groq_llm_model: str = ""
    # Gemini (free tier): used when llm_provider is "gemini". Groq takes over if it fails.
    gemini_llm_model: str = "gemini-3.5-flash-lite"

    # Mouth (text to speech)
    tts_provider: Literal["cartesia", "elevenlabs"] = "cartesia"
    # Empty = the provider's default voice.
    tts_voice: str = ""
    # ElevenLabs model id. Empty = the plugin default. Malayalam needs a v3 or v4 model.
    tts_model: str = ""

    # Eyes (screen understanding). Keys: GEMINI_API_KEY (read by the Google SDK) and
    # SHOWPATH_AGENT_INTERNAL_TOKEN (the same token as SHOWPATH_API_INTERNAL_TOKEN in services/api).
    internal_token: str = ""
    vision_provider: Literal["gemini"] = "gemini"
    # No default on purpose: model names change. Pick one from the Google AI pricing page.
    vision_model: str = ""
    # Look at most once per this many seconds, however fast the video is.
    eyes_min_interval_s: float = 1.0
    # How different two thumbnails must be (0-255 average) to count as "the screen changed".
    eyes_change_threshold: float = 6.0
    # Wait until the screen stops changing for this long before asking the vision model.
    eyes_settle_s: float = 0.8
    # Pictures sent to the vision model are shrunk to at most this width (pixels).
    eyes_max_width: int = 1024
    # Below this confidence the page counts as "unknown".
    eyes_min_confidence: float = 0.5
    # How many page cards are offered to the vision model as answer choices (the API allows 30).
    # If a product has more pages than this, the extra pages can never be recognised.
    eyes_candidates: int = 30
    # In an English meeting, let the first sentences switch to Malayalam or Hindi.
    auto_detect_language: bool = True
    groq_stt_detect_language: bool = False  # set by the code, not by hand
    # How long the customer must be silent before Maya answers. Too short cuts a question in two
    # ("How do I ...? Show me.") and the second half cancels the first.
    end_of_turn_delay_s: float = 1.0
    # If checking the screen takes longer than this, Maya first says a short filler.
    filler_after_s: float = 1.0

    # GuideEngine (step-by-step guiding). Times are in seconds.
    # A button must look at least this much like the step's target (0-1) to get the arrow.
    guide_match_threshold: float = 0.7
    # An optional step is skipped when its button is still missing after this long.
    guide_optional_wait_s: float = 3.0
    # A required step whose button is still missing after this long creates a step alert.
    guide_missing_wait_s: float = 5.0
    # After a click, wait at most this long for the Helper to report the new screen.
    guide_settle_s: float = 2.0
    # A wrong page must last this long before we say so (one wrong picture must not scare anyone).
    guide_wrong_page_confirm_s: float = 1.5
    # The same kind of note is given to Maya at most once per this many seconds.
    guide_note_gap_s: float = 8.0
    # Video arrow (no Helper): how much OCR text must look like the button name (0-1). Real tests on
    # Orvyn PMS screenshots showed 0.75 pointed at wrong buttons with similar names. OCR makes
    # small mistakes, so this is a bit lower than guide_match_threshold would be.
    guide_video_match_threshold: float = 0.85
    # A missing video-arrow button is searched for again after this many seconds.
    guide_video_retry_s: float = 1.5
    # "Now you try": seconds without progress before the next hint (sooner on a wrong page).
    practice_hint_s: float = 20.0
    practice_wrong_page_hint_s: float = 10.0
    # Offer help after this long without speech or clicks, or after this many wrong clicks.
    silence_help_s: float = 45.0
    wrong_clicks_help: int = 3

    # The exam (evals): the strict judge that checks answers against the knowledge.
    # Free Groq by default. Keep the judge the same between runs (a new judge, new scores).
    eval_judge_provider: Literal["groq", "anthropic", "gemini"] = "groq"
    # Empty = the same model as the brain (groq_llm_model, or llm_model for anthropic).
    eval_judge_model: str = ""

    # Remove background noise and other voices from the customer's microphone.
    noise_cancellation: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
