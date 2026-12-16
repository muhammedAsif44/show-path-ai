"""GuideEngine tests: recorded event sequences (what the Helper and the customer do, in order)
and what the engine answers. No network, no LiveKit, no real time."""

from showpath_agent.guide_engine import GuideEngine, GuideState, short_label
from tests.guide_helpers import (
    DASHBOARD,
    EDIT,
    EDIT_WITH_TOUR,
    INVOICES,
    REPORTS,
    Rig,
    clicked,
    el,
    workflow,
)


def state_of(engine: GuideEngine) -> GuideState:
    """Read the state through a call, so mypy does not narrow it between asserts."""
    return engine.state


def started() -> Rig:
    rig = Rig()
    rig.screen(DASHBOARD, "dashboard")
    assert "Guiding" in rig.engine.start(workflow(), "en")
    return rig


def test_correct_path_from_start_to_done() -> None:
    rig = started()
    engine, rec = rig.engine, rig.rec

    # Step 1: arrow on Sales, spoken narration, status waiting_click.
    assert state_of(engine) is GuideState.WAITING_CLICK
    first = rec.arrows()[0]
    assert first.step_id == "s1" and first.mode == "dom" and first.target.text == "Sales"
    assert first.label == "Click Sales on the left"
    assert rec.said == ["Click Sales on the left."]
    assert "status" in rec.types()
    assert rec.progress[-1] == ("create-invoice", "s1")

    # The customer clicks Sales: arrow cleared, engine checks the result.
    engine.on_click(clicked(DASHBOARD[1]))
    assert state_of(engine) is GuideState.CHECKING
    assert rec.types()[-1] == "arrow.clear"
    rig.screen(INVOICES, "invoices-list")

    # Step 2.
    assert state_of(engine) is GuideState.WAITING_CLICK
    assert rec.arrows()[-1].step_id == "s2" and rec.arrows()[-1].target.text == "New Invoice"
    engine.on_click(clicked(INVOICES[0]))
    rig.screen(EDIT_WITH_TOUR, "invoice-edit")

    # Step 3 is optional and its popup is there: the arrow points at it.
    assert rec.arrows()[-1].step_id == "s3"
    engine.on_click(clicked(EDIT_WITH_TOUR[0]))
    rig.screen(EDIT, "invoice-edit")

    # Step 4 and the end.
    assert rec.arrows()[-1].step_id == "s4"
    engine.on_click(clicked(EDIT[0]))
    assert state_of(engine) is GuideState.IDLE
    assert rec.types()[-1] == "arrow.clear"
    assert any(n.startswith("TASK_DONE") for n in rec.notes)
    assert rec.progress[-1][0] is None
    assert rec.kinds().count("click") == 4
    assert rec.kinds()[0] == "workflow_started" and rec.kinds()[-1] == "workflow_done"
    assert not rec.alerts


def test_wrong_click_keeps_the_arrow_and_gives_one_note() -> None:
    rig = started()
    engine, rec = rig.engine, rig.rec
    arrows_before = len(rec.arrows())

    engine.on_click(clicked(DASHBOARD[2]))  # Reports, not Sales
    assert rec.kinds()[-1] == "wrong_click"
    assert rec.notes[-1].startswith("WRONG_CLICK")
    assert "Reports" not in rec.notes[-1]  # no page text goes into notes for the AI
    assert state_of(engine) is GuideState.CHECKING
    assert "arrow.clear" not in rec.types()  # the arrow stays

    rig.screen(DASHBOARD, "dashboard")  # the page did not change
    assert state_of(engine) is GuideState.WAITING_CLICK
    assert len(rec.arrows()) == arrows_before  # not drawn twice
    assert len(rec.said) == 1  # narration not repeated

    engine.on_click(clicked(DASHBOARD[2]))  # again, right away: no second note
    assert len([n for n in rec.notes if n.startswith("WRONG_CLICK")]) == 1


def test_wrong_click_without_a_new_screen_returns_to_waiting_after_the_settle_time() -> None:
    rig = started()
    rig.engine.on_click(clicked(DASHBOARD[2]))
    rig.wait(2.5)
    assert state_of(rig.engine) is GuideState.WAITING_CLICK


def test_wrong_page_gives_a_note_and_points_back_then_recovers() -> None:
    rig = started()
    engine, rec = rig.engine, rig.rec
    engine.on_click(clicked(DASHBOARD[1]))
    rig.screen(INVOICES, "invoices-list")  # now on step 2 (New Invoice)
    assert state_of(engine) is GuideState.WAITING_CLICK

    rig.screen(REPORTS, "reports")  # the customer went to Reports
    assert not any(
        t.startswith("This step is on") for t in rec.said
    )  # not at once: wait to be sure
    rig.wait(2.0)
    assert state_of(engine) is GuideState.WRONG_PAGE
    said = next(t for t in rec.said if t.startswith("This step is on"))
    assert "Invoices" in said and "click 'Sales'" in said
    assert rec.arrows()[-1].step_id == "s2-back" and rec.arrows()[-1].target.text == "Sales"
    assert "wrong_page" in rec.kinds()

    rig.screen(INVOICES, "invoices-list")  # back again
    assert state_of(engine) is GuideState.WAITING_CLICK
    assert rec.arrows()[-1].step_id == "s2" and rec.arrows()[-1].target.text == "New Invoice"


def test_a_short_wrong_page_that_fixes_itself_says_nothing() -> None:
    rig = started()
    rig.engine.on_click(clicked(DASHBOARD[1]))
    rig.screen(INVOICES, "invoices-list")
    rig.screen(REPORTS, "reports")
    rig.wait(0.5)
    rig.screen(INVOICES, "invoices-list")
    rig.wait(3)
    assert state_of(rig.engine) is GuideState.WAITING_CLICK
    assert not any(t.startswith("This step is on") for t in rig.rec.said)


def test_reaching_the_next_page_by_another_route_skips_the_step() -> None:
    rig = started()
    rig.screen(INVOICES, "invoices-list")  # the customer found the Invoices page without our arrow
    assert "step_skipped" in rig.rec.kinds()
    assert rig.rec.arrows()[-1].step_id == "s2"


def test_optional_step_is_skipped_when_its_button_never_shows() -> None:
    rig = started()
    engine, rec = rig.engine, rig.rec
    engine.on_click(clicked(DASHBOARD[1]))
    rig.screen(INVOICES, "invoices-list")
    engine.on_click(clicked(INVOICES[0]))
    rig.screen(EDIT, "invoice-edit")  # no "Skip tour" popup
    assert state_of(engine) is GuideState.STEP_ACTIVE
    assert "step_skipped" not in rec.kinds()  # give it a moment first
    rig.wait(3.5)
    assert rec.kinds().count("step_skipped") == 1
    assert rec.arrows()[-1].step_id == "s4"
    assert state_of(engine) is GuideState.WAITING_CLICK
    assert not rec.alerts  # skipping an optional step is not a problem


def test_missing_required_button_creates_a_step_alert_and_one_note() -> None:
    rig = started()
    engine, rec = rig.engine, rig.rec
    engine.on_click(clicked(DASHBOARD[1]))
    renamed = [el("e-create", "Create Bill"), el("e-sales2", "Sales", "link")]
    rig.screen(renamed, "invoices-list")  # "New Invoice" was renamed
    assert state_of(engine) is GuideState.STEP_ACTIVE
    rig.wait(6)

    assert state_of(engine) is GuideState.PAUSED
    assert len(rec.alerts) == 1
    workflow_key, step_id, reason = rec.alerts[0]
    assert (workflow_key, step_id) == ("create-invoice", "s2") and "New Invoice" in reason
    assert "button_missing" in rec.kinds()
    assert len([n for n in rec.notes if n.startswith("BUTTON_MISSING")]) == 1
    rig.wait(30)
    assert len(rec.alerts) == 1  # not repeated

    # The page finishes loading and the button appears: the guide continues by itself.
    rig.screen(INVOICES, "invoices-list")
    assert state_of(engine) is GuideState.WAITING_CLICK
    assert rec.arrows()[-1].target.text == "New Invoice"


def test_a_slightly_renamed_button_still_gets_the_arrow() -> None:
    rig = started()
    rig.engine.on_click(clicked(DASHBOARD[1]))
    rig.screen([el("e-new", "New invoice +"), el("e-x", "Export")], "invoices-list")
    assert state_of(rig.engine) is GuideState.WAITING_CLICK
    assert rig.rec.arrows()[-1].target.text == "New invoice +"  # points at what it really says
    assert not rig.rec.alerts


def test_helper_lost_pauses_and_returns() -> None:
    rig = started()
    engine, rec = rig.engine, rig.rec
    engine.on_helper_status(installed=True, permitted=False, product_tab_found=True)
    assert state_of(engine) is GuideState.PAUSED
    assert rec.types()[-1] == "arrow.clear"
    assert rec.notes[-1].startswith("HELPER_LOST")
    engine.on_helper_status(installed=True, permitted=True, product_tab_found=True)
    assert state_of(engine) is GuideState.WAITING_CLICK


def test_pause_and_resume_and_stop() -> None:
    rig = started()
    rig.engine.pause()
    assert state_of(rig.engine) is GuideState.PAUSED and rig.rec.types()[-1] == "arrow.clear"
    rig.wait(30)  # a manual pause never turns into an alert
    assert not rig.rec.alerts
    rig.engine.resume()
    assert state_of(rig.engine) is GuideState.WAITING_CLICK
    rig.engine.stop()
    assert state_of(rig.engine) is GuideState.IDLE and rig.rec.progress[-1] == (None, None)


def test_cannot_start_without_a_screen_report_or_without_steps() -> None:
    rig = Rig()
    assert "not connected" in rig.engine.start(workflow())
    assert not rig.engine.active
    rig.screen(DASHBOARD, "dashboard")
    empty = workflow().model_copy(update={"steps": []})
    assert "no steps" in rig.engine.start(empty)


def test_unknown_page_does_not_block_the_guide() -> None:
    rig = Rig()
    rig.screen(DASHBOARD, None)  # page not recognised
    rig.engine.start(workflow())
    assert state_of(rig.engine) is GuideState.WAITING_CLICK


def test_the_screen_goes_stale_when_the_helper_goes_quiet() -> None:
    rig = Rig()
    rig.screen(DASHBOARD, "dashboard")
    assert rig.engine.can_point
    rig.clock.now += 120
    assert not rig.engine.can_point


def test_single_arrow_outside_a_workflow() -> None:
    rig = Rig()
    assert "not connected" in rig.engine.point_at("Sales", "Here")
    rig.screen(DASHBOARD, "dashboard")
    assert "could not find" in rig.engine.point_at("Nope", "Here")
    assert "points at" in rig.engine.point_at("Sales", "Click here")
    assert rig.rec.arrows()[-1].label == "Click here"
    rig.engine.clear_arrow()
    assert rig.rec.types()[-1] == "arrow.clear"


def test_short_label() -> None:
    assert short_label("Click Sales on the left. Then wait.", "Sales") == "Click Sales on the left"
    long = "Open the Sales menu on the left side and then press the green New Invoice button."
    assert short_label(long, "New Invoice") == "Click New Invoice"


def test_a_first_button_already_on_this_page_gets_the_arrow_at_once() -> None:
    rig = Rig()
    rig.screen(DASHBOARD, "reports")  # same buttons, but not the task's first page
    rig.engine.start(workflow(), "en")
    rig.wait(2.0)
    assert state_of(rig.engine) is GuideState.WAITING_CLICK
    assert rig.rec.arrows()[-1].target.text == "Sales"
    assert not any(t.startswith("This step is on") for t in rig.rec.said)


def test_on_the_wrong_page_the_arrow_follows_the_menu() -> None:
    rig = Rig()
    rig.engine.set_page_menus({"invoices-list": ["Sales", "New Invoice"]})
    rig.screen(DASHBOARD, "dashboard")
    rig.engine.start(workflow(), "en")
    rig.screen(INVOICES, "invoices-list")  # step 2 now
    rig.screen(REPORTS, "reports")
    rig.wait(2.0)
    assert state_of(rig.engine) is GuideState.WRONG_PAGE
    assert rig.rec.arrows()[-1].target.text == "Sales"  # open the menu first
    rig.screen([el("e-n", "New Invoice"), *REPORTS], "reports")  # the menu opened
    rig.wait(1.0)
    assert rig.rec.arrows()[-1].target.text == "New Invoice"


def test_without_an_arrow_the_real_menu_names_are_said() -> None:
    rig = Rig()
    rig.engine.set_page_menus({"invoices-list": ["Money", "Bills"]})
    rig.screen(DASHBOARD, "dashboard")
    rig.engine.start(workflow(), "en")
    rig.screen(INVOICES, "invoices-list")  # step 2 now
    rig.screen([el("e-x", "Export")], "reports")
    rig.wait(2.0)
    assert any("'Money', then 'Bills'" in t for t in rig.rec.said)
