from showpath_protocol import StepTarget

from showpath_agent.guide_matcher import (
    is_same_click,
    match_description,
    match_target,
    normalize,
    similarity,
)
from tests.guide_helpers import clicked, el


def target(text: str, role: str = "button", aria: str | None = None) -> StepTarget:
    return StepTarget(text=text, role=role, aria_label=aria)


def test_normalize_and_similarity() -> None:
    assert normalize("  + New   Invoice! ") == "new invoice"
    assert similarity("New Invoice", "new invoice") == 1.0
    assert similarity("New Invoice", "New invoice +") > 0.85
    assert similarity("New Invoice", "Create Bill") < 0.5
    assert similarity("", "x") == 0.0
    assert similarity(None, "x") == 0.0


def test_exact_and_fuzzy_matches_with_confidence() -> None:
    elements = [el("a", "Reports", "link"), el("b", "New Invoice")]
    exact = match_target(target("New Invoice"), elements)
    assert exact.element is not None and exact.element.id == "b" and exact.via == "target"
    assert exact.confidence >= 0.99
    fuzzy = match_target(target("New Invoice"), [el("c", "New invoice now")])
    assert fuzzy.element is not None and fuzzy.element.id == "c"
    assert 0.7 <= fuzzy.confidence < 1.0


def test_role_matters_a_little() -> None:
    elements = [el("link", "Save", "link"), el("btn", "Save", "button")]
    result = match_target(target("Save", "button"), elements)
    assert result.element is not None and result.element.id == "btn"


def test_aria_label_matches_icon_only_buttons() -> None:
    icon = el("gear", "", "button", aria="Settings")
    result = match_target(target("Settings"), [icon])
    assert result.element is not None and result.element.id == "gear"
    by_aria = match_target(target("Cog", aria="Settings"), [icon])
    assert by_aria.element is not None


def test_nothing_alike_gives_no_match() -> None:
    result = match_target(target("New Invoice"), [el("x", "Create Bill"), el("y", "Export")])
    assert result.element is None and result.via == "none" and result.confidence == 0.0
    assert not result.found


def test_first_element_wins_a_tie() -> None:
    elements = [el("one", "View"), el("two", "View")]
    result = match_target(target("View"), elements)
    assert result.element is not None and result.element.id == "one"


def test_description_fallback_finds_a_name_inside_the_sentence() -> None:
    elements = [el("a", "Export"), el("b", "Begin"), el("c", "OK")]
    result = match_target(
        target("New Invoice"), elements, narration="Press Begin to start a new one."
    )
    assert result.element is not None and result.element.id == "b"
    assert result.via == "description"
    assert result.confidence == 0.6
    # Very short names (OK) are too vague to find inside a sentence.
    assert match_description("Press OK now", [el("c", "OK")]).element is None


def test_description_prefers_the_longest_name() -> None:
    elements = [el("short", "Invoice"), el("long", "New Invoice")]
    found = match_description("Click New Invoice here", elements)
    assert found.element is not None and found.element.id == "long"


def test_same_click_by_id_by_name_or_not() -> None:
    expected = el("e1", "New Invoice")
    t = target("New Invoice")
    assert is_same_click(clicked(expected), expected, t, 0.7)
    assert is_same_click(clicked(el("other-id", "New Invoice")), expected, t, 0.7)  # same name
    assert not is_same_click(clicked(el("e9", "Reports", "link")), expected, t, 0.7)
