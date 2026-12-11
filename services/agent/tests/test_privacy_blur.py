import pytest
from PIL import Image

from showpath_agent.eyes.privacy_blur import OcrFailed, OcrLine, PrivacyBlur, sensitive_spans
from tests.eyes_helpers import FakeOcr


@pytest.mark.parametrize(
    "text",
    [
        "Total: Rs 12,500.00",
        "Call 98765 43210 now",
        "priya.k@example.com",
        "GSTIN 29ABCDE1234F1Z5",
        "Invoice INV-2025-0042",
        "token abcdefghijklmnopqrstuvwxyz",
        "Due 12/03/2026",
    ],
)
def test_private_text_is_found(text: str) -> None:
    assert sensitive_spans(text) != []


@pytest.mark.parametrize("text", ["New Invoice", "Sales", "Create your first customer"])
def test_plain_labels_are_left_alone(text: str) -> None:
    assert sensitive_spans(text) == []


def test_overlapping_matches_merge_into_one_box() -> None:
    # "a1@b.com" is both an email and a token with a digit: still one box.
    assert sensitive_spans("mail a1@b.com now") == [(5, 13)]
    assert len(sensitive_spans("123 456")) == 2


def test_boxes_are_painted_solid_black_and_original_is_untouched() -> None:
    image = Image.new("RGB", (400, 100), (255, 255, 255))
    line = OcrLine(text="Total 12500", box=(0, 20, 220, 60))
    blurred, count = PrivacyBlur(FakeOcr([line])).apply(image)
    assert count == 1
    assert blurred.getpixel((190, 40)) == (0, 0, 0)  # over the number
    assert blurred.getpixel((5, 40)) == (255, 255, 255)  # "Total" stays readable
    assert image.getpixel((190, 40)) == (255, 255, 255)  # original not modified


def test_no_private_text_means_no_boxes() -> None:
    line = OcrLine(text="New Invoice", box=(0, 0, 100, 20))
    _, count = PrivacyBlur(FakeOcr([line])).apply(Image.new("RGB", (200, 50), "white"))
    assert count == 0


def test_ocr_failure_raises_so_nothing_unblurred_is_sent() -> None:
    with pytest.raises(OcrFailed):
        PrivacyBlur(FakeOcr(fail=True)).apply(Image.new("RGB", (50, 50)))
