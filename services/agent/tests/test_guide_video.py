"""GuideEngine without the Helper: arrows over the shared-screen video (mode "video")."""

from showpath_agent.guide_engine import GuideEngine, GuideState
from showpath_agent.video_arrow import VideoMatch
from tests.guide_helpers import DASHBOARD, Rig, workflow

SALES_BOX = (0.1, 0.2, 0.1, 0.05)


def video_rig() -> Rig:
    rig = Rig()
    rig.rec.video = True  # a screen is shared, but the Helper never reports
    return rig


def state_of(engine: GuideEngine) -> GuideState:
    return engine.state


def answer(rig: Rig, box: tuple[float, float, float, float] | None, text: str = "x") -> None:
    """The OCR finishes: it found the button at `box`, or (None) did not find it."""
    _, token = rig.rec.located[-1]
    rig.engine.on_video_match(token, None if box is None else VideoMatch(box, 0.95, text))


def started_on_video() -> Rig:
    rig = video_rig()
    assert "Guiding" in rig.engine.start(workflow(), "en")
    answer(rig, SALES_BOX, "Sales")
    return rig


def test_without_the_helper_the_arrow_is_a_video_arrow_with_a_box() -> None:
    rig = started_on_video()
    arrow = rig.rec.arrows()[-1]
    assert arrow.mode == "video" and arrow.step_id == "s1"
    assert arrow.target.box is not None and [b.root for b in arrow.target.box] == list(SALES_BOX)
    assert rig.engine.state is GuideState.WAITING_CLICK
    assert rig.rec.said == ["Click Sales on the left."]
    assert rig.rec.located[0][0].text == "Sales"
    assert "status" in rig.rec.types()


def test_cannot_start_with_neither_helper_nor_shared_screen() -> None:
    rig = Rig()
    assert "no screen is shared" in rig.engine.start(workflow())
    assert not rig.engine.active


def test_a_new_page_means_the_step_is_done_and_the_next_arrow_is_looked_for() -> None:
    rig = started_on_video()
    rig.engine.on_video_changed()
    rig.engine.on_video_screen("invoices-list")  # the customer reached the next step's page
    assert "step_skipped" in rig.rec.kinds() or "click" in rig.rec.kinds()
    assert rig.rec.located[-1][0].text == "New Invoice"
    answer(rig, (0.5, 0.3, 0.12, 0.05), "New Invoice")
    assert rig.rec.arrows()[-1].step_id == "s2" and rig.rec.arrows()[-1].mode == "video"


def test_the_button_vanishing_from_the_picture_counts_as_the_click() -> None:
    rig = started_on_video()
    rig.engine.on_video_changed()
    rig.engine.on_video_screen("dashboard")  # same page, but the screen changed (a menu opened)
    assert rig.rec.located[-1][0].text == "Sales"  # first: look again for the same button
    answer(rig, None)  # not found
    assert "click" not in rig.rec.kinds()  # one miss is not enough (OCR can miss a word)
    rig.wait(1.2)
    answer(rig, None)  # still not found
    assert rig.rec.kinds().count("click") == 1
    assert "arrow.clear" in rig.rec.types()
    rig.wait(2.5)  # settle, then the next step is searched on the picture
    assert rig.rec.located[-1][0].text == "New Invoice"


def test_a_screen_change_where_the_button_stays_changes_nothing() -> None:
    rig = started_on_video()
    arrows = len(rig.rec.arrows())
    rig.engine.on_video_changed()
    rig.engine.on_video_screen("dashboard")
    answer(rig, SALES_BOX)  # still there, same place
    assert rig.engine.state is GuideState.WAITING_CLICK
    assert len(rig.rec.arrows()) == arrows and "click" not in rig.rec.kinds()


def test_when_the_page_moves_a_little_the_arrow_follows_the_button() -> None:
    rig = started_on_video()
    rig.engine.on_video_changed()
    rig.engine.on_video_screen("dashboard")
    answer(rig, (0.1, 0.35, 0.1, 0.05))  # moved down (a banner appeared)
    last = rig.rec.arrows()[-1]
    assert last.target.box is not None and last.target.box[1].root == 0.35
    assert len(rig.rec.said) == 1  # not read out twice


def test_a_changed_screen_without_a_page_check_is_verified_after_a_while() -> None:
    rig = started_on_video()
    rig.engine.on_video_changed()  # the page check never finishes (Google busy)
    located = len(rig.rec.located)
    rig.wait(5)
    assert len(rig.rec.located) > located  # the engine looked again by itself


def test_a_missing_button_is_searched_again_and_then_alerted_once() -> None:
    rig = video_rig()
    rig.engine.start(workflow(), "en")
    for _ in range(40):  # every search finds nothing
        if rig.rec.located and rig.engine.state is not GuideState.PAUSED:
            answer(rig, None)
        rig.wait(0.5)
    assert len(rig.rec.alerts) == 1
    assert rig.engine.state is GuideState.PAUSED
    assert len(rig.rec.located) >= 3  # it kept trying in between


def test_an_old_ocr_answer_is_ignored() -> None:
    rig = video_rig()
    rig.engine.start(workflow(), "en")
    stale_token = rig.rec.located[-1][1]
    rig.engine.on_video_match(stale_token + 5, VideoMatch(SALES_BOX, 1.0, "Sales"))
    assert not rig.rec.arrows()
    rig.engine.on_video_match(stale_token, VideoMatch(SALES_BOX, 1.0, "Sales"))
    assert len(rig.rec.arrows()) == 1


def test_the_helper_connecting_moves_the_arrow_to_the_real_page() -> None:
    rig = started_on_video()
    rig.engine.on_helper_status(installed=True, permitted=True, product_tab_found=True)
    rig.screen(DASHBOARD, "dashboard")  # the Helper's first screen report
    arrow = rig.rec.arrows()[-1]
    assert arrow.mode == "dom" and arrow.target.text == "Sales" and arrow.step_id == "s1"
    assert len(rig.rec.said) == 1  # the step is not read out again
    assert rig.engine.mode == "dom"


def test_losing_the_helper_while_sharing_switches_to_video_instead_of_pausing() -> None:
    rig = Rig()
    rig.screen(DASHBOARD, "dashboard")
    rig.rec.video = True
    rig.engine.start(workflow(), "en")
    assert rig.rec.arrows()[-1].mode == "dom"
    rig.engine.on_helper_status(installed=True, permitted=False, product_tab_found=True)
    assert state_of(rig.engine) is not GuideState.PAUSED
    assert rig.rec.types()[-1] == "arrow.clear"  # the old arrow on the page is removed
    assert rig.rec.located[-1][0].text == "Sales"
    answer(rig, SALES_BOX)
    assert rig.rec.arrows()[-1].mode == "video"
    assert not any(n.startswith("HELPER_LOST") for n in rig.rec.notes)


def test_single_video_arrow_without_a_task() -> None:
    rig = video_rig()
    assert rig.engine.mode == "video"
    assert "shared screen" in rig.engine.show_video_box("Click here", SALES_BOX)
    arrow = rig.rec.arrows()[-1]
    assert arrow.mode == "video" and arrow.step_id == "adhoc"
    rig.engine.clear_arrow()
    assert rig.rec.types()[-1] == "arrow.clear"
