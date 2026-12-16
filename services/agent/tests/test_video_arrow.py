from PIL import Image
from showpath_protocol import StepTarget

from showpath_agent.eyes.privacy_blur import OcrLine
from showpath_agent.video_arrow import (
    LockedOcr,
    VideoLocator,
    boxes_close,
    find_in_lines,
    to_fractions,
)


class FakeOcr:
    def __init__(self, lines: list[OcrLine]) -> None:
        self.lines = lines
        self.seen_sizes: list[tuple[int, int]] = []

    def read(self, image: Image.Image) -> list[OcrLine]:
        self.seen_sizes.append(image.size)
        return self.lines


def line(text: str, left: float, top: float, right: float, bottom: float) -> OcrLine:
    return OcrLine(text=text, box=(left, top, right, bottom))


def target(text: str, aria: str | None = None) -> StepTarget:
    return StepTarget(text=text, role="button", aria_label=aria)


def test_pixels_become_fractions_of_the_picture() -> None:
    # The example from the explanation: 1920x1080 picture, box from (960, 540) to (1152, 594).
    x, y, w, h = to_fractions((960, 540, 1152, 594), (1920, 1080), pad=0)
    assert (x, y, w, h) == (0.5, 0.5, 0.1, 0.05)


def test_the_box_is_grown_a_little_and_kept_inside_the_picture() -> None:
    x, y, w, h = to_fractions((0, 0, 100, 20), (200, 100), pad=0.2)
    assert x == 0.0 and y == 0.0  # cannot go outside the picture
    assert 0.5 < w < 0.6 and 0.2 < h < 0.3
    x, y, w, h = to_fractions((190, 90, 200, 100), (200, 100))
    assert x + w <= 1.0 and y + h <= 1.0
    assert to_fractions((1, 1, 2, 2), (0, 0)) == (0.0, 0.0, 0.0, 0.0)


def test_the_fractions_do_not_depend_on_the_picture_size() -> None:
    big = to_fractions((960, 540, 1152, 594), (1920, 1080))
    small = to_fractions((480, 270, 576, 297), (960, 540))
    assert boxes_close(big, small, 0.001)


def test_boxes_close() -> None:
    assert boxes_close((0.5, 0.5, 0.1, 0.05), (0.51, 0.5, 0.1, 0.05))
    assert not boxes_close((0.5, 0.5, 0.1, 0.05), (0.6, 0.5, 0.1, 0.05))


def test_finds_the_line_that_reads_like_the_target() -> None:
    lines = [line("Reports", 10, 10, 90, 30), line("New Invoice", 400, 100, 520, 130)]
    found = find_in_lines(target("New Invoice"), lines, (1000, 500), 0.75)
    assert found is not None and found.text == "New Invoice" and found.confidence == 1.0
    x, y, _, _ = found.box
    assert 0.38 < x < 0.41 and 0.18 < y < 0.2


def test_small_ocr_mistakes_still_match() -> None:
    found = find_in_lines(
        target("New Invoice"), [line("New lnvoice", 0, 0, 100, 20)], (200, 100), 0.75
    )
    assert found is not None and found.confidence >= 0.75


def test_aria_label_is_used_when_the_text_is_not_on_screen() -> None:
    found = find_in_lines(
        target("Gear", aria="Settings"), [line("Settings", 0, 0, 80, 20)], (200, 100), 0.75
    )
    assert found is not None


def test_a_word_inside_a_longer_line_gets_only_its_part_of_the_line() -> None:
    long_line = line("Open Sales report now", 0, 0, 210, 20)  # 10 px per letter
    found = find_in_lines(target("Sales"), [long_line], (1000, 100), 0.9)
    assert found is not None
    x, _, w, _ = found.box
    assert 0.03 < x < 0.06 and w < 0.1  # around letters 5 to 10, not the whole line


def test_a_word_inside_another_word_is_not_a_match() -> None:
    assert (
        find_in_lines(target("Sales"), [line("Wholesales today", 0, 0, 160, 20)], (200, 100), 0.9)
        is None
    )


def test_nothing_alike_gives_none_and_ties_go_to_the_first_in_reading_order() -> None:
    assert (
        find_in_lines(target("New Invoice"), [line("Export", 0, 0, 50, 10)], (100, 100), 0.75)
        is None
    )
    lines = [line("Save", 300, 300, 340, 320), line("Save", 10, 10, 50, 30)]
    found = find_in_lines(target("Save"), lines, (400, 400), 0.75)
    assert found is not None and found.box[0] < 0.1  # the top-left one


async def test_locator_reads_the_newest_picture_and_shrinks_big_ones() -> None:
    ocr = FakeOcr([line("Save", 160, 80, 240, 120)])
    image = Image.new("RGB", (3200, 1800))
    locator = VideoLocator(LockedOcr(ocr), lambda: image, 0.75)
    match = await locator.locate(target("Save"))
    assert match is not None
    assert ocr.seen_sizes == [(1600, 900)]  # shrunk before OCR
    assert 0.09 < match.box[0] < 0.11  # 160 / 1600
    assert await VideoLocator(LockedOcr(ocr), lambda: None, 0.75).locate(target("Save")) is None


def test_a_label_that_is_only_the_start_of_the_target_is_not_a_match() -> None:
    # Found on the real Orvyn PMS screenshots: the text "Guest" is not the "Guest Name" field.
    assert (
        find_in_lines(target("Guest Name"), [line("Guest", 0, 0, 50, 20)], (200, 100), 0.75) is None
    )


def test_a_button_label_wrapped_onto_two_lines_is_found_as_one_button() -> None:
    # "Mark as" / "Clean" is one button; "Mark as" / "Dirty" is another one.
    lines = [
        line("Mark as", 1250, 480, 1320, 495),
        line("Clean", 1262, 498, 1308, 512),
        line("Mark as", 1250, 553, 1320, 568),
        line("Dirty", 1262, 571, 1308, 585),
    ]
    found = find_in_lines(target("Mark as Clean"), lines, (1440, 900), 0.75)
    assert found is not None and found.text == "Mark as Clean"
    assert found.box[1] < 0.6 * 0.9 and found.box[1] * 900 < 500  # the first button, not the second
    assert find_in_lines(target("Mark as Dirty"), lines, (1440, 900), 0.75) is not None


def test_buttons_with_similar_names_are_not_mixed_up_at_the_default_threshold() -> None:
    # Wrong matches seen on the real Orvyn PMS screenshots at 0.75.
    threshold = 0.85
    size = (1440, 900)
    cases = [
        ("Cancel Booking", "+ New Booking"),
        ("Select Room Type", "Select Room & Dates"),
        ("Guest Name", "Guest Dates"),
    ]
    for wanted, other in cases:
        assert find_in_lines(target(wanted), [line(other, 0, 0, 100, 20)], size, threshold) is None
    # ...while OCR joining or splitting a word, or one wrong letter, still works.
    assert find_in_lines(target("Check Out"), [line("CheckOut", 0, 0, 80, 20)], size, threshold)
    assert find_in_lines(
        target("New Invoice"), [line("New lnvoice", 0, 0, 80, 20)], size, threshold
    )
