import json
from pathlib import Path

import pytest
from PIL import Image

from showpath_agent.eval_pages import LabelsError, load_labels, score
from showpath_agent.eyes.page_detector import PageDetector
from showpath_agent.eyes.privacy_blur import PrivacyBlur
from showpath_agent.providers.vision import FakeVision
from tests.eyes_helpers import FakeOcr, fake_api


def folder_with(tmp_path: Path, labels: object, files: list[str]) -> Path:
    (tmp_path / "labels.json").write_text(json.dumps(labels), encoding="utf-8")
    for name in files:
        Image.new("RGB", (64, 64), "white").save(tmp_path / name)
    return tmp_path


def test_missing_or_bad_labels_are_clear_errors(tmp_path: Path) -> None:
    with pytest.raises(LabelsError):
        load_labels(tmp_path)
    with pytest.raises(LabelsError):
        load_labels(folder_with(tmp_path, ["a.png"], []))


def test_label_pointing_at_a_missing_file_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(LabelsError):
        load_labels(folder_with(tmp_path, {"gone.png": "dashboard"}, []))


async def test_accuracy_is_counted(tmp_path: Path) -> None:
    folder = folder_with(
        tmp_path, {"a.png": "invoices-list", "b.png": "dashboard"}, ["a.png", "b.png"]
    )
    detector = PageDetector(
        fake_api(), FakeVision("invoices-list"), PrivacyBlur(FakeOcr()), 100, 8, 0.5
    )
    report = await score(folder, detector)
    assert (report.total, report.correct) == (2, 1)
    assert report.misses == [("b.png", "dashboard", "invoices-list")]
