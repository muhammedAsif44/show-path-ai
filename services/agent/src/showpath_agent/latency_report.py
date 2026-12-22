"""Proof of speed: reads Maya's per-turn timing lines from a log and prints median and p90.

Every answer Maya gives writes one line like this (see timing.py):
  turn 3 | end of turn 0.42s | LLM first word 0.71s | first audio 0.28s | total 1.52s | tokens 8+2
"total" is the number customers feel: they stop talking -> Maya's voice starts.

Use it after a real meeting:
  pnpm run dev:agent 2>&1 | tee agent.log      (have the meeting, then stop the agent)
  pnpm run latency -- agent.log
No AI, no network: it only reads the text file. Lines without timings are skipped.
"""

import argparse
import re
import statistics
import sys
from dataclasses import dataclass, field
from pathlib import Path

TURN = re.compile(
    r"turn \d+ \| end of turn (?P<eot>[\d.]+s|-) \| LLM first word (?P<llm>[\d.]+s|-)"
    r" \| first audio (?P<tts>[\d.]+s|-) \| total (?P<total>[\d.]+s|-)"
    r" \| tokens (?P<inp>\d+)\+(?P<out>\d+)"
)
GOAL_SECONDS = 2.0  # the product promise: Maya starts to answer in about 2 seconds


def _sec(text: str) -> float | None:
    return None if text == "-" else float(text.rstrip("s"))


@dataclass
class Timings:
    end_of_turn: list[float] = field(default_factory=list)
    llm_first: list[float] = field(default_factory=list)
    tts_first: list[float] = field(default_factory=list)
    total: list[float] = field(default_factory=list)
    input_tokens: list[int] = field(default_factory=list)
    output_tokens: list[int] = field(default_factory=list)


def parse(lines: list[str]) -> Timings:
    out = Timings()
    for line in lines:
        match = TURN.search(line)
        if not match:
            continue
        for key, bucket in (
            ("eot", out.end_of_turn),
            ("llm", out.llm_first),
            ("tts", out.tts_first),
            ("total", out.total),
        ):
            value = _sec(match.group(key))
            if value is not None:
                bucket.append(value)
        out.input_tokens.append(int(match.group("inp")))
        out.output_tokens.append(int(match.group("out")))
    return out


def percentile(values: list[float], share: float) -> float:
    """The value below which `share` of the answers fall (nearest rank; 0.5 = median)."""
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, round(share * len(ordered) + 0.4999) - 1))
    return ordered[index]


def render(t: Timings) -> str:
    if not t.total:
        return "No timing lines found. Did the agent answer at least once?"
    rows = [("Part", "Median", "p90", "Answers")]
    for name, values in (
        ("Customer stops -> Maya's voice (total)", t.total),
        ("End of turn decided", t.end_of_turn),
        ("Brain first word", t.llm_first),
        ("Voice first sound", t.tts_first),
    ):
        if values:
            rows.append(
                (
                    name,
                    f"{statistics.median(values):.2f}s",
                    f"{percentile(values, 0.9):.2f}s",
                    str(len(values)),
                )
            )
    width = max(len(r[0]) for r in rows)
    text = "\n".join(f"{a:<{width}}  {b:>7}  {c:>7}  {d:>7}" for a, b, c, d in rows)
    within = sum(1 for v in t.total if v <= GOAL_SECONDS)
    median = statistics.median(t.total)
    verdict = "MET" if median <= GOAL_SECONDS else "NOT MET"
    tokens = (
        f"{statistics.mean(t.input_tokens):.0f} in + {statistics.mean(t.output_tokens):.0f} out"
    )
    return (
        f"{text}\n\nGoal: reply starts within {GOAL_SECONDS:.0f}s (median): {verdict}."
        f" {within} of {len(t.total)} answers were within it.\n"
        f"Tokens per answer (average): {tokens}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Median and p90 answer speed from an agent log.")
    parser.add_argument("log", type=Path, help="text file with the agent's console output")
    args = parser.parse_args(argv)
    if not args.log.is_file():
        print(f"{args.log} not found", file=sys.stderr)
        return 2
    print(render(parse(args.log.read_text(encoding="utf-8", errors="replace").splitlines())))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
