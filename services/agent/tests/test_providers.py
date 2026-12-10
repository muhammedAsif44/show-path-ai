from typing import Any

import pytest
from livekit.agents import NOT_GIVEN

from showpath_agent.config import Settings
from showpath_agent.providers import factory
from showpath_agent.providers.llm import with_effort


def fake_builder(name: str) -> Any:
    return lambda settings: (name, settings)


@pytest.fixture
def fake_builders(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(factory, "STT_BUILDERS", {"deepgram": fake_builder("deepgram")})
    monkeypatch.setattr(factory, "LLM_BUILDERS", {"anthropic": fake_builder("anthropic")})
    monkeypatch.setattr(
        factory,
        "TTS_BUILDERS",
        {"cartesia": fake_builder("cartesia"), "elevenlabs": fake_builder("elevenlabs")},
    )


@pytest.mark.usefixtures("fake_builders")
@pytest.mark.parametrize("tts_name", ["cartesia", "elevenlabs"])
def test_factory_picks_the_providers_from_settings(tts_name: str) -> None:
    settings = Settings(tts_provider=tts_name)
    providers = factory.build_providers(settings)
    assert providers.stt[0] == "deepgram"  # type: ignore[index]
    assert providers.llm[0] == "anthropic"  # type: ignore[index]
    assert providers.tts[0] == tts_name  # type: ignore[index]


def test_unknown_provider_names_are_rejected_by_settings() -> None:
    with pytest.raises(ValueError):
        Settings(tts_provider="robot")


def test_default_model_and_effort() -> None:
    settings = Settings()
    assert settings.llm_model == "claude-sonnet-5-5"
    assert settings.llm_effort == "low"


def test_with_effort_adds_output_config_and_keeps_other_fields() -> None:
    assert with_effort(NOT_GIVEN, "low") == {"output_config": {"effort": "low"}}
    extra = {"metadata": {"user_id": "x"}, "output_config": {"format": "keep"}}
    result = with_effort(extra, "medium")
    assert result == {
        "metadata": {"user_id": "x"},
        "output_config": {"format": "keep", "effort": "medium"},
    }
    assert extra["output_config"] == {"format": "keep"}  # the original is not changed
