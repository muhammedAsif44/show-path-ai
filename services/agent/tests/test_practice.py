""" "Now you try" practice: no arrows, hints one level at a time, "Well done!" at the end."""

from showpath_agent.guide_engine import GuideEngine, GuideState
from showpath_agent.practice import HintLadder
from tests.guide_helpers import DASHBOARD, EDIT, INVOICES, REPORTS, Rig, clicked, workflow


def practising() -> Rig:
    rig = Rig()
    rig.screen(DASHBOARD, "dashboard")
    assert "Practice" in rig.engine.start(workflow(), "en", practice=True)
    return rig


def state_of(engine: GuideEngine) -> GuideState:
    return engine.state


def test_ladder_goes_up_one_level_at_a_time_and_resets_on_a_new_step() -> None:
    ladder = HintLadder(after_s=20, wrong_page_after_s=10, last_progress=0)
    assert ladder.due(19, wrong_page=False) is None
    assert ladder.due(20, wrong_page=False) == 1
    assert ladder.due(30, wrong_page=False) is None  # another full wait before level 2
    assert ladder.due(40, wrong_page=False) == 2
    ladder.next_step(41)
    assert ladder.level == 0
    assert ladder.due(51, wrong_page=True) == 1  # sooner on the wrong page
    ladder.progress(55)
    assert ladder.due(70, wrong_page=False) is None  # progress restarted the timer
    for now in (75, 95, 115):
        ladder.due(now, wrong_page=False)
    assert ladder.level == 3
    ladder.next_step(120)
    assert ladder.level == 3  # level 3 guides to the end
    assert ladder.due(500, wrong_page=False) is None


def test_practice_alone_shows_no_arrow_and_ends_with_well_done() -> None:
    rig = practising()
    engine, rec = rig.engine, rig.rec
    assert state_of(engine) is GuideState.WAITING_CLICK
    assert rec.arrows() == [] and rec.said == []

    engine.on_click(clicked(DASHBOARD[1]))
    rig.screen(INVOICES, "invoices-list")
    engine.on_click(clicked(INVOICES[0]))
    rig.screen(EDIT, "invoice-edit")
    rig.wait(4)  # the optional tour step is skipped
    engine.on_click(clicked(EDIT[0]))

    assert state_of(engine) is GuideState.IDLE
    assert rec.arrows() == []
    assert rec.said[-1] == "Well done! You did it yourself."
    assert "practice_done" in rec.kinds() and "hint" not in rec.kinds()


def test_stuck_customer_gets_tip_then_arrow_then_full_guidance() -> None:
    rig = practising()
    engine, rec = rig.engine, rig.rec
    engine.set_page_menus({"invoices-list": ["Sales", "Invoices"]})

    rig.wait(19.5)
    assert "hint" not in rec.kinds()
    rig.wait(1)
    assert rec.said == ["Look for 'Sales' on this page."]  # level 1: a spoken tip, no arrow
    assert rec.arrows() == [] and engine.hint_level == 1

    rig.wait(20)
    assert engine.hint_level == 2
    assert rec.arrows()[-1].step_id == "s1"  # level 2: the arrow and the step's words
    assert rec.said[-1] == "Click Sales on the left."

    # Next step: back to level 0, no arrow. On the wrong page the tip comes sooner.
    engine.on_click(clicked(DASHBOARD[1]))
    rig.screen(REPORTS, "reports")
    assert engine.hint_level == 0
    arrows = len(rec.arrows())
    rig.wait(10.5)
    assert rec.said[-1] == "It's under Sales in the menu."
    assert len(rec.arrows()) == arrows

    rig.wait(10)  # level 2: arrow towards the page
    rig.wait(10)  # level 3: full guidance from now on
    assert engine.hint_level == 3
    assert "No problem, I will show you each step now." in rec.said
    rig.screen(INVOICES, "invoices-list")
    assert rec.arrows()[-1].step_id == "s2"
    engine.on_click(clicked(INVOICES[0]))
    rig.screen(EDIT, "invoice-edit")
    rig.wait(4)  # the optional tour step is not there
    assert rec.arrows()[-1].step_id == "s4"  # still guided after level 3


def test_practice_needs_the_helper() -> None:
    rig = Rig()
    rig.rec.video = True  # only a shared screen, no Helper report
    assert "needs the Showpath Helper" in rig.engine.start(workflow(), "en", practice=True)


def test_help_is_offered_after_wrong_clicks_and_after_silence() -> None:
    rig = Rig()
    rig.screen(DASHBOARD, "dashboard")
    rig.engine.start(workflow(), "en")
    for _ in range(3):
        rig.engine.on_click(clicked(DASHBOARD[2]))
        rig.wait(2.5)
    assert any(n.startswith("HELP_OFFER") for n in rig.rec.notes)

    quiet = Rig()
    quiet.screen(DASHBOARD, "dashboard")
    quiet.wait(44)
    assert not quiet.rec.notes
    quiet.wait(2)
    assert quiet.rec.notes[-1].startswith("QUIET")
    quiet.wait(100)
    assert len(quiet.rec.notes) == 1  # once, until the customer does something
    quiet.engine.customer_spoke()
    quiet.wait(46)
    assert len(quiet.rec.notes) == 2
