from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any

import pytest

from showpath_agent.costs import UsageMeter
from showpath_agent.languages import detect
from showpath_agent.providers import avatar
from showpath_agent.speech_text import clean_for_speech, clean_stream


def test_language_is_read_from_the_script() -> None:
    assert detect("ബുക്കിംഗ് എങ്ങനെ ഉണ്ടാക്കാം") == "ml"
    assert detect("बुकिंग कैसे बनाएं") == "hi"
    assert detect("Click New Booking please") is None
    assert detect("ok") is None


def test_money_dates_and_gst_become_speakable() -> None:
    assert clean_for_speech("Pay ₹1,250.00 by 05/03/2026.") == "Pay 1250 rupees by 5 March 2026."
    assert "रुपये" in clean_for_speech("₹99", "hi")
    assert clean_for_speech("GST 29ABCDE1234F1Z5").startswith("GST 2 9 A B C D E")
    assert clean_for_speech("Room 12/45/2026") == "Room 12/45/2026"


async def test_a_number_split_over_pieces_is_still_cleaned() -> None:
    async def pieces() -> AsyncIterator[str]:
        for piece in ("It costs ₹1,", "250. Then press Save."):
            yield piece

    out = "".join([part async for part in clean_stream(pieces(), "en")])
    assert out == "It costs 1250 rupees. Then press Save."


def test_usage_totals() -> None:
    now = [0.0]
    meter = UsageMeter(clock=lambda: now[0])
    meter.avatar_started()
    now[0] = 90.0
    meter.avatar_stopped()
    meter.on_metrics(SimpleNamespace(type="stt_metrics", audio_duration=30.0))
    meter.on_metrics(SimpleNamespace(type="tts_metrics", characters_count=120))
    meter.on_metrics(SimpleNamespace(type="llm_metrics", prompt_tokens=10, completion_tokens=5))
    assert meter.totals() == {
        "avatar_minutes": 1.5,
        "speech_to_text_minutes": 0.5,
        "voice_characters": 120,
        "ai_input_tokens": 10,
        "ai_output_tokens": 5,
    }


class Sink:
    next_in_chain = None


class FakeSession:
    def __init__(self) -> None:
        self.voice = Sink()
        self.output = SimpleNamespace(audio=self.voice, replace_audio_tail=self.replace)

    def replace(self, sink: Any) -> None:
        self.output.audio = sink


class FakeAvatar:
    avatar_identity = "fake-avatar"

    def __init__(self, works: bool) -> None:
        self.works, self.closed = works, False

    async def start(self, agent_session: Any, room: Any) -> None:
        if self.works:
            agent_session.replace(Sink())

    async def wait_for_join(self, *, timeout: float | None = 30.0) -> None:
        return None

    async def aclose(self) -> None:
        self.closed = True


@pytest.mark.parametrize("works", [True, False])
async def test_a_broken_avatar_leaves_the_voice_working(
    works: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeAvatar(works)
    monkeypatch.setitem(avatar.AVATAR_BUILDERS, "fake", lambda _id: fake)
    session = FakeSession()
    events: list[str] = []
    face = avatar.Face(
        session,  # type: ignore[arg-type]
        lambda: events.append("on"),
        lambda: events.append("off"),
    )
    assert await face.start("fake", "x", SimpleNamespace()) is works  # type: ignore[arg-type]
    await face.stop()
    assert session.output.audio is session.voice and fake.closed
    assert events == (["on", "off"] if works else ["off"])
