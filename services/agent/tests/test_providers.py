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


def test_groq_is_a_valid_choice_for_brain_and_ears() -> None:
    settings = Settings(llm_provider="groq", stt_provider="groq")
    assert settings.llm_provider == "groq" and settings.stt_provider == "groq"
    assert settings.groq_stt_model == "whisper-large-v3-turbo"
    assert settings.groq_llm_model == ""  # no guessed default: model names change


def test_groq_needs_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    from showpath_agent.providers import llm, stt
    from showpath_agent.providers.errors import ProviderConfigError

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(ProviderConfigError, match="GROQ_API_KEY"):
        stt.build_groq(Settings())
    with pytest.raises(ProviderConfigError, match="GROQ_API_KEY"):
        llm.build_groq(Settings(groq_llm_model="some-model"))


def test_groq_brain_needs_a_model_name(monkeypatch: pytest.MonkeyPatch) -> None:
    from showpath_agent.providers import llm
    from showpath_agent.providers.errors import ProviderConfigError

    monkeypatch.setenv("GROQ_API_KEY", "test-key-not-real")
    with pytest.raises(ProviderConfigError, match="GROQ_LLM_MODEL"):
        llm.build_groq(Settings())


def test_groq_builders_create_the_plugin_objects(monkeypatch: pytest.MonkeyPatch) -> None:
    from livekit.plugins import groq

    from showpath_agent.providers import llm, stt

    monkeypatch.setenv("GROQ_API_KEY", "test-key-not-real")
    settings = Settings(groq_llm_model="example-model")
    assert isinstance(llm.build_groq(settings), groq.LLM)
    assert isinstance(stt.build_groq(settings), groq.STT)


def test_elevenlabs_model_and_voice_come_from_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    from livekit.plugins import elevenlabs

    from showpath_agent.providers import tts

    monkeypatch.setenv("ELEVEN_API_KEY", "test-key-not-real")
    built = tts.build_elevenlabs(Settings(tts_voice="voice123", tts_model="eleven_v4_turbo"))
    assert isinstance(built, elevenlabs.TTS)
    assert built.model == "eleven_v4_turbo"
