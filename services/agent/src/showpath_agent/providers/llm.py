"""Brain: Claude through LiveKit's Anthropic plugin. Reads ANTHROPIC_API_KEY from the environment.

The plugin has no "effort" option, but its chat() passes extra request fields through to the
Anthropic SDK. We add output_config={"effort": ...}: "low" makes Claude answer faster, which
matters most in a voice conversation. We do NOT send temperature: current models reject it.
"""

import os
from typing import Any

from livekit.agents import NOT_GIVEN, NotGivenOr, llm
from livekit.plugins import anthropic, google, groq

from showpath_agent.config import Settings
from showpath_agent.providers.errors import ProviderConfigError


def with_effort(extra_kwargs: NotGivenOr[dict[str, Any]], effort: str) -> dict[str, Any]:
    """Copy the extra request fields and set output_config.effort (other keys kept)."""
    extra = dict(extra_kwargs) if isinstance(extra_kwargs, dict) else {}
    output_config = dict(extra.get("output_config") or {})
    output_config["effort"] = effort
    extra["output_config"] = output_config
    return extra


class EffortAnthropicLLM(anthropic.LLM):
    def __init__(self, *, effort: str, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._effort = effort

    def chat(self, *, extra_kwargs: NotGivenOr[dict[str, Any]] = NOT_GIVEN, **kwargs: Any) -> Any:
        return super().chat(extra_kwargs=with_effort(extra_kwargs, self._effort), **kwargs)


def build_anthropic(settings: Settings) -> llm.LLM[Any]:
    return EffortAnthropicLLM(
        model=settings.llm_model,
        max_tokens=settings.llm_max_tokens,
        effort=settings.llm_effort,
    )


def build_groq(settings: Settings) -> llm.LLM[Any]:
    """Groq's free tier through LiveKit's Groq plugin. The model must support tool calling."""
    if not os.environ.get("GROQ_API_KEY"):
        raise ProviderConfigError("GROQ_API_KEY is not set (services/agent/.env).")
    if not settings.groq_llm_model:
        raise ProviderConfigError(
            "SHOWPATH_AGENT_GROQ_LLM_MODEL is empty. Pick a model that supports tool calling "
            "from https://console.groq.com/docs/models and put it in services/agent/.env."
        )
    return groq.LLM(model=settings.groq_llm_model, max_completion_tokens=settings.llm_max_tokens)


def build_gemini_only(settings: Settings) -> llm.LLM[Any]:
    key = os.environ.get("GEMINI_API_KEY", "")
    if not key:
        raise ProviderConfigError("GEMINI_API_KEY is not set (services/agent/.env).")
    return google.LLM(model=settings.gemini_llm_model, api_key=key)


def build_gemini(settings: Settings) -> llm.LLM[Any]:
    """Google's free tier. If it fails or hits its limit, Groq answers instead (when set up)."""
    gemini = build_gemini_only(settings)
    if not (os.environ.get("GROQ_API_KEY") and settings.groq_llm_model):
        return gemini
    return llm.FallbackAdapter([gemini, build_groq(settings)], attempt_timeout=10.0)


def build_judge_llm(settings: Settings) -> llm.LLM[Any]:
    """The model that grades answers in the exam (evals). Same builders as the brain."""
    if settings.eval_judge_provider == "groq":
        model = settings.eval_judge_model or settings.groq_llm_model
        return build_groq(settings.model_copy(update={"groq_llm_model": model}))
    if settings.eval_judge_provider == "gemini":
        model = settings.eval_judge_model or settings.gemini_llm_model
        return build_gemini_only(settings.model_copy(update={"gemini_llm_model": model}))
    model = settings.eval_judge_model or settings.llm_model
    return build_anthropic(settings.model_copy(update={"llm_model": model}))
