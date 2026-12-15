import pytest

from showpath_agent.evals.judge import JudgeError, parse_verdict
from showpath_agent.evals.scorers import (
    Score,
    ToolCall,
    missing_facts,
    opened_workflow,
    says_not_sure,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("I'm not sure about that - I can connect you with our team.", True),
        ("I’m not sure about that – I can connect you with our team.", True),
        ("Sorry, I can connect you with the team.", True),
        ("Click the three dots, then Cancel Booking.", False),
        ("", False),
    ],
)
def test_says_not_sure(text: str, expected: bool) -> None:
    assert says_not_sure(text) is expected


def test_missing_facts_ignores_case_and_curly_quotes() -> None:
    answer = "You can pick Walk‑in? No: Walk-in, website, OTA or the travel agency."
    assert missing_facts(answer, ["walk-in", "Website", "OTA"]) == []
    assert missing_facts("Only Confirmed.", ["Confirmed", "Checked In"]) == ["Checked In"]


def test_opened_workflow_needs_the_right_task_from_get_workflow() -> None:
    calls = [
        ToolCall("search_knowledge", "{}", "Task: Cancel a booking ..."),  # a search does not count
        ToolCall("get_workflow", "{}", "Task: Create a booking. Make one.\nStep 1: ..."),
    ]
    assert opened_workflow("Create a booking", calls) is True
    assert opened_workflow("Cancel a booking", calls) is False
    assert opened_workflow("Create a booking", []) is False


def test_score_counts_unanswered_separately() -> None:
    score = Score("x", passed=3, total=5, unanswered=1)
    assert score.value == 0.75
    assert score.meets(0.75) and not score.meets(0.8)
    nothing = Score("x", passed=0, total=2, unanswered=2)
    assert nothing.value is None and not nothing.meets(0.0)


def test_judge_answers_are_read_even_when_wrapped() -> None:
    ok = parse_verdict('Here you go:\n```json\n{"supported": true, "unsupported": []}\n```')
    assert ok.supported is True
    bad = parse_verdict('{"supported": true, "unsupported": ["It costs 5 dollars"]}')
    assert bad.supported is False  # a listed claim always wins over a sloppy "true"
    assert bad.unsupported == ["It costs 5 dollars"]
    for broken in ("no json here", '{"unsupported": []}', "{not json}"):
        with pytest.raises(JudgeError):
            parse_verdict(broken)
