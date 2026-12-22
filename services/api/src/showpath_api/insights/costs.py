"""Estimate what one meeting cost, from the usage the agent saved and prices set in .env.

The prices are the company's own (SHOWPATH_API_COST_*). With every price at 0 we say "unknown"
instead of showing a fake zero.
"""

from collections.abc import Mapping

from showpath_api.config import Settings


def rates_set(settings: Settings) -> bool:
    return any(
        (
            settings.cost_avatar_per_minute,
            settings.cost_stt_per_minute,
            settings.cost_tts_per_1k_chars,
            settings.cost_llm_per_1m_input_tokens,
            settings.cost_llm_per_1m_output_tokens,
        )
    )


def meeting_cost(usage: Mapping[str, float] | None, settings: Settings) -> float | None:
    """USD for one meeting, or None when we cannot say (no usage saved, or no prices set)."""
    if not usage or not rates_set(settings):
        return None
    return round(
        usage.get("avatar_minutes", 0) * settings.cost_avatar_per_minute
        + usage.get("speech_to_text_minutes", 0) * settings.cost_stt_per_minute
        + usage.get("voice_characters", 0) / 1000 * settings.cost_tts_per_1k_chars
        + usage.get("ai_input_tokens", 0) / 1_000_000 * settings.cost_llm_per_1m_input_tokens
        + usage.get("ai_output_tokens", 0) / 1_000_000 * settings.cost_llm_per_1m_output_tokens,
        4,
    )
