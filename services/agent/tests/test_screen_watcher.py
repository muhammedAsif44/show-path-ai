import asyncio

import pytest
from PIL import Image

from showpath_agent.eyes.frame_sampler import FrameSampler
from showpath_agent.eyes.page_detector import PageDetector
from showpath_agent.eyes.privacy_blur import PrivacyBlur
from showpath_agent.eyes.screen_watcher import ScreenWatcher
from showpath_agent.providers.vision import FakeVision, PageChoice
from tests.eyes_helpers import FakeOcr, fake_api, solid


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class SlowVision(FakeVision):
    async def detect_page(self, png: bytes, choices: list[PageChoice]) -> str:
        await asyncio.sleep(0.15)
        return await super().detect_page(png, choices)


def make(vision: FakeVision | None = None, clock: Clock | None = None):  # type: ignore[no-untyped-def]
    vision = vision or FakeVision("invoices-list")
    clock = clock or Clock()
    events: list[str] = []
    watcher = ScreenWatcher(
        PageDetector(fake_api(), vision, PrivacyBlur(FakeOcr()), 100, 30, 0.5),
        FrameSampler(6.0),
        min_interval_s=1.0,
        settle_s=0.0,
        filler_after_s=0.01,
        on_looking=lambda looking: events.append(f"looking={looking}"),
        on_slow=lambda: events.append("filler"),
        log_fields={"meeting_id": "m1"},
        clock=clock,
    )
    return watcher, vision, clock, events


async def test_vision_runs_only_when_the_screen_changed() -> None:
    watcher, vision, clock, _ = make()
    watcher.on_frame(solid(200))
    await watcher.refresh()
    assert vision.calls == 1 and watcher.current.page_id == "invoices-list"
    for _ in range(5):  # same screen again and again
        clock.now += 2
        watcher.on_frame(solid(200))
        await watcher.refresh()
    assert vision.calls == 1
    clock.now += 2
    watcher.on_frame(solid(30))  # the page really changed
    await watcher.refresh()
    assert vision.calls == 2


async def test_frames_are_throttled() -> None:
    watcher, _, clock, _ = make()
    assert watcher.wants_frame()
    watcher.on_frame(solid(200))
    assert not watcher.wants_frame()
    clock.now += 1.5
    assert watcher.wants_frame()


async def test_status_looking_is_sent_around_each_check() -> None:
    watcher, _, _, events = make()
    watcher.on_frame(solid(200))
    await watcher.refresh()
    assert events == ["looking=True", "looking=False"]


async def test_filler_only_when_a_tool_waits_and_the_check_is_slow() -> None:
    watcher, _, _, events = make(SlowVision("dashboard"))
    watcher.on_frame(solid(200))
    await watcher.refresh()  # background check: no filler
    assert "filler" not in events
    watcher.on_frame(solid(30))
    await watcher.refresh(announce=True)  # a tool is waiting
    assert "filler" in events


async def test_stop_forgets_the_screen() -> None:
    watcher, _, _, _ = make()
    watcher.on_frame(solid(200))
    await watcher.refresh()
    watcher.stop()
    assert not watcher.sharing and watcher.current.page_id is None


async def test_a_snapshot_replaces_the_picture_check() -> None:
    watcher, vision, _, _ = make()
    watcher.on_frame(solid(200))
    watcher.on_snapshot(await watcher._detector.from_snapshot("/invoices", [], []))
    await watcher.refresh()
    assert vision.calls == 0 and watcher.current.source == "snapshot"


async def test_a_failing_vision_call_does_not_crash() -> None:
    class Broken(FakeVision):
        async def detect_page(self, png: bytes, choices: list[PageChoice]) -> str:
            raise RuntimeError("boom")

    watcher, _, _, events = make(Broken())
    watcher.on_frame(solid(200))
    await watcher.refresh()
    assert watcher.current.page_id is None and events[-1] == "looking=False"


def test_pictures_are_images_not_files() -> None:
    assert isinstance(solid(1), Image.Image)


async def test_a_failed_check_is_tried_again_and_then_succeeds() -> None:
    class Flaky(FakeVision):
        tries = 0

        async def detect_page(self, png: bytes, choices: list[PageChoice]) -> str:
            self.tries += 1
            if self.tries == 1:
                raise RuntimeError("google busy")
            return await super().detect_page(png, choices)

    watcher, vision, clock, _ = make(Flaky("invoices-list"))
    assert isinstance(vision, Flaky)
    watcher.on_frame(solid(200))
    await watcher.refresh()
    assert watcher.current.page_id is None  # first try failed
    clock.now += 10  # a few seconds pass
    await watcher.refresh()
    assert vision.tries == 2 and watcher.current.page_id == "invoices-list"


async def test_retries_stop_after_the_limit() -> None:
    class Dead(FakeVision):
        tries = 0

        async def detect_page(self, png: bytes, choices: list[PageChoice]) -> str:
            self.tries += 1
            raise RuntimeError("down")

    watcher, vision, clock, _ = make(Dead())
    assert isinstance(vision, Dead)
    watcher.on_frame(solid(200))
    for _ in range(10):
        clock.now += 10
        await watcher.refresh()
    assert vision.tries == 4  # the first try plus 3 retries, then it stops


async def test_filler_also_fires_when_the_check_was_already_running(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from showpath_agent.eyes import screen_watcher

    monkeypatch.setattr(screen_watcher, "FRESH_FRAME_WAIT_S", 0.001)
    watcher, _, _, events = make(SlowVision("dashboard"))
    watcher.on_frame(solid(200))
    background = asyncio.create_task(watcher.refresh())  # a check starts by itself
    await asyncio.sleep(0.02)  # it is running; no tool has asked yet
    assert "filler" not in events
    await watcher.refresh(announce=True)  # now a tool waits for the same check
    await background
    assert "filler" in events


async def test_no_filler_when_the_answer_is_already_known() -> None:
    watcher, _, _, events = make()
    watcher.on_frame(solid(200))
    await watcher.refresh()
    await watcher.refresh(announce=True)  # nothing changed: instant answer
    assert "filler" not in events


async def test_a_tool_waits_for_a_brand_new_frame_so_a_just_made_change_is_seen() -> None:
    watcher, vision, clock, _ = make()
    watcher.on_frame(solid(200))
    await watcher.refresh()
    assert vision.calls == 1
    assert not watcher.wants_frame()  # too soon for a normal frame

    async def screen_changes_now() -> None:
        await asyncio.sleep(0.05)
        assert watcher.wants_frame()  # the tool is waiting: the next frame is welcome at once
        watcher.on_frame(solid(30))

    task = asyncio.create_task(screen_changes_now())
    await watcher.refresh(announce=True)
    await task
    assert vision.calls == 2  # the change was checked before the tool answered


async def test_a_still_screen_does_not_hold_the_tool_up_for_long(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from showpath_agent.eyes import screen_watcher

    monkeypatch.setattr(screen_watcher, "FRESH_FRAME_WAIT_S", 0.05)
    watcher, vision, _, _ = make()
    watcher.on_frame(solid(200))
    await watcher.refresh()
    await watcher.refresh(announce=True)  # no new frame arrives; it still answers
    assert vision.calls == 1
    assert not watcher.wants_frame()
