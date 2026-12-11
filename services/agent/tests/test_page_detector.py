import json

import pytest

from showpath_agent.eyes.page_detector import UNKNOWN, PageDetector, parse_answer
from showpath_agent.eyes.privacy_blur import PrivacyBlur
from showpath_agent.providers.vision import FakeVision
from tests.eyes_helpers import FakeOcr, fake_api, solid

TITLES = {"invoices-list": "Invoices", "dashboard": "Dashboard"}


def answer(page_id: object, confidence: object = 0.9, elements: object = None) -> str:
    return json.dumps(
        {"page_id": page_id, "confidence": confidence, "visible_elements": elements or []}
    )


def test_valid_answer_is_accepted() -> None:
    result = parse_answer(answer("invoices-list", 0.8, ["New Invoice"]), TITLES, 0.5)
    assert (result.page_id, result.title, result.source) == ("invoices-list", "Invoices", "vision")
    assert result.visible_elements == ["New Invoice"]


@pytest.mark.parametrize(
    "raw",
    [
        answer("not-a-real-page"),
        answer("invoices-list", 0.2),
        answer("unknown"),
        answer(None),
        "not json",
        "[1, 2]",
        "",
    ],
)
def test_bad_or_unsure_answers_become_unknown(raw: str) -> None:
    assert parse_answer(raw, TITLES, 0.5).page_id is None


def test_confidence_is_clamped_and_elements_are_cleaned() -> None:
    result = parse_answer(
        answer("dashboard", 7, ["  Sales\x00menu  ", "", 5, "x" * 500] + ["a"] * 50), TITLES, 0.5
    )
    assert result.confidence == 1.0
    assert result.visible_elements[0] == "Sales menu"
    assert all(len(e) <= 80 for e in result.visible_elements)
    assert len(result.visible_elements) <= 20


def detector(vision: FakeVision, ocr: FakeOcr | None = None) -> PageDetector:
    return PageDetector(
        fake_api(),
        vision,
        PrivacyBlur(ocr or FakeOcr()),
        max_width=100,
        candidates=8,
        min_confidence=0.5,
    )


async def test_picture_path_returns_the_page() -> None:
    vision = FakeVision("invoices-list")
    result = await detector(vision).from_image(solid(100))
    assert result.page_id == "invoices-list" and vision.calls == 1


async def test_ocr_failure_means_no_vision_call() -> None:
    vision = FakeVision("invoices-list")
    result = await detector(vision, FakeOcr(fail=True)).from_image(solid(100))
    assert result == UNKNOWN and vision.calls == 0


async def test_snapshot_path_uses_the_api_match() -> None:
    vision = FakeVision()
    hit = await detector(vision).from_snapshot("/invoices", ["Invoices"], ["New Invoice"])
    assert (hit.page_id, hit.source, hit.visible_elements) == (
        "invoices-list",
        "snapshot",
        ["New Invoice"],
    )
    miss = await detector(vision).from_snapshot("/nowhere", [], [])
    assert miss.page_id is None
    assert vision.calls == 0  # snapshots never use the picture path
