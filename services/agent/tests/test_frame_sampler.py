from PIL import Image, ImageDraw

from showpath_agent.eyes.frame_sampler import FrameSampler
from tests.eyes_helpers import solid


def test_first_picture_counts_as_changed() -> None:
    assert FrameSampler(6.0).push(solid(200)) is True


def test_identical_picture_is_not_a_change() -> None:
    sampler = FrameSampler(6.0)
    sampler.push(solid(200))
    assert sampler.push(solid(200)) is False


def test_tiny_difference_is_ignored() -> None:
    sampler = FrameSampler(6.0)
    sampler.push(solid(200))
    blink = solid(200)
    ImageDraw.Draw(blink).rectangle((0, 0, 3, 3), fill=(0, 0, 0))  # a blinking cursor
    assert sampler.push(blink) is False


def test_real_change_is_detected_then_quiet_again() -> None:
    sampler = FrameSampler(6.0)
    sampler.push(solid(200))
    assert sampler.push(solid(40)) is True
    assert sampler.push(solid(40)) is False


def test_keeps_only_the_latest_picture() -> None:
    sampler = FrameSampler(6.0)
    first, second = solid(200), solid(40)
    sampler.push(first)
    sampler.push(second)
    assert sampler.latest is second


def test_clear_forgets_everything() -> None:
    sampler = FrameSampler(6.0)
    sampler.push(solid(200))
    sampler.clear()
    assert sampler.latest is None
    assert sampler.push(solid(200)) is True


def test_slow_drift_is_caught_against_the_last_change() -> None:
    sampler = FrameSampler(6.0)
    sampler.push(solid(100))
    results = [sampler.push(solid(100 + step * 3)) for step in range(1, 6)]
    assert True in results  # many small steps add up to a real change


def test_picture_type_is_not_changed() -> None:
    image: Image.Image = solid(10)
    FrameSampler(6.0).push(image)
    assert image.size == (320, 200)


def test_a_new_picture_size_counts_as_a_change() -> None:
    sampler = FrameSampler(6.0)
    sampler.push(solid(120, (160, 100)))
    assert sampler.push(solid(120, (160, 100))) is False
    assert sampler.push(solid(120, (320, 200))) is True  # same look, sharper size
    assert sampler.push(solid(120, (320, 200))) is False
