from pathlib import Path

from showpath_agent.latency_report import main, parse, percentile, render
from showpath_agent.timing import TurnTiming, summary

LOG = [
    "INFO starting worker",
    summary(1, TurnTiming(0.4, 0.7, 0.3, 1.5, 800, 20)),
    '{"message": "' + summary(2, TurnTiming(0.5, 0.9, 0.3, 1.9, 900, 30)) + '"}',
    summary(3, TurnTiming(None, 1.6, 0.4, 2.8, 1000, 40)),
    "turn 4 | something else entirely",
]


def test_parse_reads_plain_and_json_lines_and_skips_others() -> None:
    t = parse(LOG)
    assert t.total == [1.5, 1.9, 2.8]
    assert t.end_of_turn == [0.4, 0.5]  # turn 3 had no end-of-turn number
    assert t.input_tokens == [800, 900, 1000]


def test_percentile_nearest_rank() -> None:
    values = [float(n) for n in range(1, 11)]
    assert percentile(values, 0.5) == 5.0
    assert percentile(values, 0.9) == 9.0
    assert percentile([3.0], 0.9) == 3.0


def test_render_says_goal_met_when_median_is_within_two_seconds() -> None:
    text = render(parse(LOG))
    assert "MET." in text and "NOT MET" not in text
    assert "2 of 3 answers were within it" in text
    assert "900 in + 30 out" in text


def test_render_says_not_met_and_handles_no_lines() -> None:
    slow = [summary(1, TurnTiming(0.5, 2.0, 0.5, 3.5, 1, 1))]
    assert "NOT MET" in render(parse(slow))
    assert "No timing lines" in render(parse(["nothing here"]))


def test_main_reads_a_file(tmp_path: Path, capsys: object) -> None:
    log = tmp_path / "agent.log"
    log.write_text("\n".join(LOG), encoding="utf-8")
    assert main([str(log)]) == 0
    assert main([str(tmp_path / "missing.log")]) == 2
