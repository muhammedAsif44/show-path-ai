"""Brain: Claude through LiveKit's Anthropic plugin. Reads ANTHROPIC_API_KEY from the environment.

The plugin has no "effort" option, but its chat() passes extra request fields through to the
Anthropic SDK. We add output_config={"effort": ...}: "low" makes Claude answer faster, which
matters most in a voice conversation. We do NOT send temperature: current models reject it.
"""

from typing import Any

from livekit.agents import NOT_GIVEN, NotGivenOr, llm
from livekit.plugins import anthropic

from showpath_agent.config import Settings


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
