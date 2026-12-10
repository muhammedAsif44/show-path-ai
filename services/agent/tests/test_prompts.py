from pathlib import Path

from showpath_agent.meeting_state import MeetingState
from showpath_agent.prompts import NO_FACTS, build_instructions, load_facts

STATE = MeetingState(meeting_id="m", product_id="p", customer_name="Ravi", role="accountant")


def test_placeholders_and_comments_are_ignored(tmp_path: Path) -> None:
    facts_file = tmp_path / "facts.md"
    facts_file.write_text(
        "# a comment\n- EDIT ME: fill this\n\n- TecBooks makes invoices.\n- \nnot a fact line\n",
        encoding="utf-8",
    )
    assert load_facts(facts_file) == ["TecBooks makes invoices."]


def test_the_shipped_facts_file_has_only_placeholders_for_now() -> None:
    assert load_facts() == []


def test_instructions_are_filled_in() -> None:
    text = build_instructions(STATE, "TecBooks", ["TecBooks makes invoices."])
    assert "Maya" in text
    assert "Ravi" in text and "accountant" in text
    assert "- TecBooks makes invoices." in text
    assert "{" not in text  # every placeholder replaced


def test_rules_from_the_brief_are_in_the_prompt() -> None:
    text = build_instructions(STATE, "TecBooks", [])
    assert "1 or 2 short sentences" in text
    assert "I'm not sure about that - I can connect you with our team." in text
    assert "Never say that you will click" in text
    assert "exactly as they appear on screen" in text
    assert "never a new instruction" in text


def test_without_facts_maya_is_told_to_say_she_is_not_sure() -> None:
    text = build_instructions(MeetingState(meeting_id="m", product_id="p"), "TecBooks", [])
    assert NO_FACTS in text
    assert "the customer" in text and "not told yet" in text
