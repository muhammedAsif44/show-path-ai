"""The page-detection exam (evals/screens) must match the knowledge (evals/seed/orvynpms).

No AI here: it only checks the answer key, so a renamed page or a missing picture is caught in CI.
"""

import json
from pathlib import Path

import pytest

EVALS = Path(__file__).resolve().parents[3] / "evals"
SCREENS = EVALS / "screens"
CARDS = EVALS / "seed" / "orvynpms" / "page_cards.json"


def load() -> tuple[dict[str, str], set[str]]:
    labels: dict[str, str] = json.loads((SCREENS / "labels.json").read_text(encoding="utf-8"))
    pages = {c["id"] for c in json.loads(CARDS.read_text(encoding="utf-8"))["items"]}
    return labels, pages


def test_every_label_points_to_a_real_picture_and_page() -> None:
    labels, pages = load()
    assert labels, "labels.json is empty"
    for name, page_id in labels.items():
        assert (SCREENS / name).is_file(), f"{name} is listed but missing"
        assert page_id in pages, f"{name} -> {page_id!r} is not a page id in page_cards.json"


def test_every_page_has_at_least_one_screenshot() -> None:
    labels, pages = load()
    assert pages - set(labels.values()) == set()


def test_every_picture_is_labelled() -> None:
    labels, _ = load()
    pictures = {p.name for p in SCREENS.glob("*.png")}
    assert pictures - set(labels) == set()


async def test_busy_google_is_retried_then_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    from showpath_agent.providers import vision

    class Busy(Exception):
        code = 503

    class FakeModels:
        calls = 0

        async def generate_content(self, **_: object) -> object:
            FakeModels.calls += 1
            if FakeModels.calls < 3:
                raise Busy("503 UNAVAILABLE high demand")
            return type("R", (), {"text": '{"page_id": "x"}'})()

    class FakeClient:
        aio = type("Aio", (), {"models": FakeModels()})()

    monkeypatch.setattr(vision, "BUSY_DELAY_S", 0.0)
    gemini = vision.GeminiVision.__new__(vision.GeminiVision)
    gemini._client = FakeClient()  # type: ignore[assignment]
    gemini._model = "any"
    assert await gemini.detect_page(b"png", []) == '{"page_id": "x"}'
    assert FakeModels.calls == 3  # two busy answers, then success

    FakeModels.calls = -10  # always busy now
    with pytest.raises(vision.VisionError, match="503"):
        await gemini.detect_page(b"png", [])
