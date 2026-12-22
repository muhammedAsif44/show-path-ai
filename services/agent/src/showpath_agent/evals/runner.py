"""Runs the whole exam and turns the raw answers into scores.

Parts (each can be switched off):  pages = screenshots, questions = the question list,
workflows = expected buttons of each task. The runner only coordinates; scorers.py decides.
"""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path

from showpath_agent.eval_pages import Report as PageReport
from showpath_agent.eval_pages import score as score_pages
from showpath_agent.evals.asker import Answer, Asker
from showpath_agent.evals.data import Question, WorkflowExpect
from showpath_agent.evals.judge import Judge
from showpath_agent.evals.scorers import (
    Score,
    invented_labels,
    missing_facts,
    normalise,
    opened_workflow,
    says_not_sure,
)
from showpath_agent.eyes.page_detector import PageDetector
from showpath_agent.knowledge_client import KnowledgeClient

ALL_PARTS = ("pages", "questions", "workflows")


@dataclass
class QuestionResult:
    question: Question
    answer: Answer | None = None
    error: str | None = None  # no answer at all (service busy or broken)
    not_sure_ok: bool | None = None
    workflow_ok: bool | None = None
    facts_missing: list[str] | None = None
    grounded: bool | None = None
    unsupported: list[str] = field(default_factory=list)
    invented: list[str] = field(default_factory=list)  # quoted names not in the tool results
    judge_error: str | None = None

    @property
    def expected(self) -> str:
        q = self.question
        if q.workflow:
            return f"open task {q.workflow}"
        if q.facts:
            return "answer contains: " + ", ".join(q.facts)
        return "say she is not sure"

    @property
    def failed(self) -> bool:
        return (
            self.not_sure_ok is False
            or self.workflow_ok is False
            or bool(self.facts_missing)
            or self.grounded is False
            or bool(self.invented)
        )


@dataclass
class ButtonResult:
    workflow: str
    step: int
    expected: str
    actual: str
    ok: bool


@dataclass
class Results:
    pages: PageReport | None = None
    questions: list[QuestionResult] = field(default_factory=list)
    buttons: list[ButtonResult] = field(default_factory=list)
    scores: list[Score] = field(default_factory=list)


async def with_retries[T](make: Callable[[], Awaitable[T]], retries: int, delay_s: float) -> T:
    """Call make(); if it raises, wait and try again, up to `retries` more times."""
    for attempt in range(retries + 1):
        try:
            return await make()
        except Exception:
            if attempt == retries:
                raise
            await asyncio.sleep(delay_s)
    raise AssertionError("unreachable")  # pragma: no cover


async def check_buttons(
    client: KnowledgeClient, expectations: list[WorkflowExpect]
) -> list[ButtonResult]:
    """Does step N of each task point at the exact text and role we expect? (no AI)"""
    out: list[ButtonResult] = []
    for expect in expectations:
        workflow = await client.workflow(expect.workflow)
        steps = workflow["steps"] if workflow else []
        for item in expect.steps:
            wanted = f"{item.text} ({item.role})"
            if item.step > len(steps):
                out.append(
                    ButtonResult(expect.workflow, item.step, wanted, "(no such step)", False)
                )
                continue
            target = steps[item.step - 1]["target"]
            actual = f"{target.get('text', '')} ({target.get('role', '')})"
            same = normalise(target.get("text", "")) == normalise(item.text) and normalise(
                target.get("role", "")
            ) == normalise(item.role)
            out.append(ButtonResult(expect.workflow, item.step, wanted, actual, same))
    return out


async def run_question(
    q: Question,
    asker: Asker,
    judge: Judge,
    workflow_names: dict[str, str],
    retries: int,
    delay_s: float,
) -> QuestionResult:
    result = QuestionResult(question=q)
    try:
        answer = await with_retries(lambda: asker.ask(q.question), retries, delay_s)
    except Exception as error:
        result.error = f"{type(error).__name__}: {str(error)[:120]}"
        return result
    result.answer = answer
    unsure = says_not_sure(answer.text)
    result.not_sure_ok = unsure if q.should_say_not_sure else not unsure
    if q.workflow:
        result.workflow_ok = opened_workflow(workflow_names[q.workflow], answer.calls)
    if q.facts:
        result.facts_missing = missing_facts(answer.text, q.facts)
    if not unsure and answer.text:  # a "not sure" answer makes no claims to check
        result.invented = invented_labels(answer.text, answer.evidence)
        try:
            verdict = await with_retries(
                lambda: judge.check(q.question, answer.text, answer.evidence), retries, delay_s
            )
            result.grounded, result.unsupported = verdict.supported, verdict.unsupported
        except Exception as error:
            result.judge_error = f"{type(error).__name__}: {str(error)[:120]}"
    return result


def score_questions(rs: list[QuestionResult]) -> list[Score]:
    """The four question measures. A question with no answer at all is 'unanswered', not wrong."""

    def count(
        name: str, items: list[QuestionResult], ok: Callable[[QuestionResult], bool]
    ) -> Score:
        unanswered = sum(1 for r in items if r.error is not None)
        passed = sum(1 for r in items if r.error is None and ok(r))
        return Score(name, passed, len(items), unanswered)

    claims = [r for r in rs if r.error is None and r.answer and not says_not_sure(r.answer.text)]
    grounded = Score(
        "groundedness",
        sum(1 for r in claims if r.grounded),
        len(claims),
        sum(1 for r in claims if r.judge_error),
    )
    scores = [
        count(
            "workflow_chosen", [r for r in rs if r.question.workflow], lambda r: bool(r.workflow_ok)
        ),
        count("key_facts", [r for r in rs if r.question.facts], lambda r: not r.facts_missing),
        grounded,
        Score("exact_labels", sum(1 for r in claims if not r.invented), len(claims)),
        count("not_sure_correct", rs, lambda r: bool(r.not_sure_ok)),
    ]
    return [x for x in scores if x.total > 0]


async def run_exam(
    *,
    parts: set[str],
    questions: list[Question],
    expectations: list[WorkflowExpect],
    asker: Asker,
    judge: Judge,
    client: KnowledgeClient,
    detector: PageDetector | None,
    screens_dir: Path,
    retries: int = 2,
    delay_s: float = 3.0,
) -> Results:
    results = Results()
    if "pages" in parts:
        assert detector is not None
        results.pages = await score_pages(screens_dir, detector)
        pages = results.pages
        results.scores.append(Score("page_accuracy", pages.correct, pages.total, len(pages.errors)))
    if "questions" in parts:
        names: dict[str, str] = {}
        for q in questions:
            if q.workflow and q.workflow not in names:
                found = await client.workflow(q.workflow)
                if found is None:
                    raise ValueError(
                        f"questions.yaml {q.id}: no task {q.workflow!r} in the library"
                    )
                names[q.workflow] = str(found["name"])
        for q in questions:
            results.questions.append(await run_question(q, asker, judge, names, retries, delay_s))
        results.scores += score_questions(results.questions)
    if "workflows" in parts:
        results.buttons = await check_buttons(client, expectations)
        good = sum(1 for b in results.buttons if b.ok)
        results.scores.append(Score("workflow_buttons", good, len(results.buttons)))
    return results
