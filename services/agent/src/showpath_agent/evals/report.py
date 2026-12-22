"""Shows the scores: a table for the terminal, a Markdown file with every failure, and pass/fail."""

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from showpath_agent.evals.data import Thresholds
from showpath_agent.evals.runner import Results
from showpath_agent.evals.scorers import Score

LABELS = {
    "page_accuracy": "Page accuracy (screenshots)",
    "workflow_chosen": "Right task chosen",
    "key_facts": "Key facts in the answer",
    "groundedness": "Groundedness (judge)",
    "exact_labels": "No invented menu names",
    "not_sure_correct": "Says 'not sure' correctly",
    "workflow_buttons": "Task buttons match the notes",
}


@dataclass
class Meta:
    product: str
    brain: str
    judge: str
    vision: str


def minimum(thresholds: Thresholds, name: str) -> float:
    return float(getattr(thresholds, name))


def failed_measures(results: Results, thresholds: Thresholds) -> list[str]:
    """Names of the measures below their minimum (or with nothing measurable)."""
    return [s.name for s in results.scores if not s.meets(minimum(thresholds, s.name))]


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.0%}"


def _row(score: Score, thresholds: Thresholds) -> tuple[str, str, str, str, str]:
    need = minimum(thresholds, score.name)
    answered = score.total - score.unanswered
    detail = f"{score.passed}/{answered}" + (
        f" (+{score.unanswered} no answer)" if score.unanswered else ""
    )
    return (
        LABELS.get(score.name, score.name),
        _pct(score.value),
        detail,
        f">= {need:.0%}",
        "PASS" if score.meets(need) else "FAIL",
    )


def render_table(results: Results, thresholds: Thresholds) -> str:
    rows = [("Measure", "Score", "Items", "Needs", "Result")] + [
        _row(s, thresholds) for s in results.scores
    ]
    widths = [max(len(r[i]) for r in rows) for i in range(5)]
    lines = ["  ".join(cell.ljust(widths[i]) for i, cell in enumerate(r)) for r in rows]
    lines.insert(1, "  ".join("-" * w for w in widths))
    return "\n".join(lines)


def render_markdown(results: Results, thresholds: Thresholds, meta: Meta, today: date) -> str:
    out = [
        f"# Maya exam report {today.isoformat()}",
        "",
        f"Product: {meta.product} | brain: {meta.brain} | judge: {meta.judge}"
        f" | vision: {meta.vision}",
        "",
        "```",
        render_table(results, thresholds),
        "```",
        "",
    ]
    failures = 0
    if results.pages and (results.pages.misses or results.pages.errors):
        out.append("## Screenshots\n")
        for name, expected, got in results.pages.misses:
            out.append(f"- WRONG `{name}`: expected `{expected}`, got `{got}`")
            failures += 1
        for name, why in results.pages.errors:
            out.append(f"- NO ANSWER `{name}`: {why}")
        out.append("")
    bad = [r for r in results.questions if r.failed or r.error or r.judge_error]
    if bad:
        out.append("## Questions\n")
    for r in bad:
        failures += 1
        out.append(f"### {r.question.id}: {r.question.question}")
        out.append(f"- Expected: {r.expected}")
        if r.error:
            out.append(f"- NO ANSWER: {r.error}")
        else:
            assert r.answer is not None
            out.append(f"- Actual: {r.answer.text or '(empty)'}")
            tools = ", ".join(f"{c.name}({c.arguments})" for c in r.answer.calls) or "none"
            out.append(f"- Tools called: {tools}")
            if r.workflow_ok is False:
                out.append("- Problem: the expected task was not opened")
            if r.facts_missing:
                out.append(f"- Problem: missing facts: {', '.join(r.facts_missing)}")
            if r.not_sure_ok is False:
                out.append(
                    "- Problem: 'not sure' was wrong (said it when she should not, or missed it)"
                )
            if r.grounded is False:
                out.append(
                    "- Problem: unsupported claims: "
                    + "; ".join(r.unsupported or ["(none listed)"])
                )
            if r.invented:
                out.append("- Problem: names not in the library: " + "; ".join(r.invented))
            if r.judge_error:
                out.append(f"- Judge could not decide: {r.judge_error}")
        out.append("")
    wrong = [b for b in results.buttons if not b.ok]
    if wrong:
        out.append("## Task buttons\n")
        for b in wrong:
            failures += 1
            out.append(
                f"- `{b.workflow}` step {b.step}: expected {b.expected}, library has {b.actual}"
            )
        out.append("")
    if failures == 0:
        out.append("No failures.\n")
    return "\n".join(out)


def write_report(folder: Path, text: str, today: date) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{today.isoformat()}.md"
    path.write_text(text, encoding="utf-8")
    return path
