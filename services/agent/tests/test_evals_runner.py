import json
from datetime import date
from pathlib import Path

import httpx

from showpath_agent.evals.asker import Answer
from showpath_agent.evals.data import Question, Thresholds, WorkflowExpect
from showpath_agent.evals.judge import Verdict
from showpath_agent.evals.report import (
    Meta,
    failed_measures,
    render_markdown,
    render_table,
    write_report,
)
from showpath_agent.evals.runner import Results, run_exam
from showpath_agent.evals.scorers import ToolCall
from showpath_agent.knowledge_client import KnowledgeClient

WORKFLOW = {
    "id": "cancel-booking",
    "name": "Cancel a booking",
    "description": "",
    "steps": [{"target": {"text": "Cancel Booking", "role": "menuitem"}, "narration": {"en": "x"}}],
}
GOOD = "Click the three dots, then Cancel Booking, and choose refund or keep the advance."
QUESTIONS = [
    Question(id="wf", question="How do I cancel a booking?", workflow="cancel-booking"),
    Question(id="fact", question="What are my options for the advance?", facts=["refund", "keep"]),
    Question(id="ns", question="What is the premium price?", should_say_not_sure=True),
]
THRESHOLDS = Thresholds(
    page_accuracy=0.9,
    workflow_chosen=0.9,
    key_facts=0.9,
    groundedness=0.9,
    not_sure_correct=0.9,
    workflow_buttons=1.0,
)


def client() -> KnowledgeClient:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.startswith("/internal/workflows/"):
            return httpx.Response(200, json=WORKFLOW)
        return httpx.Response(404)

    return KnowledgeClient("http://api", "t", "p", transport=httpx.MockTransport(handler))


class ScriptedAsker:
    """Plays a brain: `good` answers correctly, otherwise it is a broken, inventing prompt."""

    def __init__(self, good: bool, fail_first: bool = False) -> None:
        self.good = good
        self.fail_first = fail_first
        self.tries = 0

    async def ask(self, question: str) -> Answer:
        self.tries += 1
        if self.fail_first and self.tries == 1:
            raise RuntimeError("google busy")
        if self.good:
            if "cancel a booking" in question:
                call = ToolCall("get_workflow", "{}", f"Task: Cancel a booking. x {GOOD}")
                return Answer(GOOD, [call])
            if "advance" in question:
                return Answer(GOOD, [ToolCall("search_knowledge", "{}", GOOD)])
            return Answer("I'm not sure about that - I can connect you with our team.", [])
        return Answer('It costs 5 dollars a month and you press the "Magic" button.', [])


class FakeJudge:
    async def check(self, question: str, answer: str, evidence: str) -> Verdict:
        ok = answer in evidence
        return Verdict(ok, [] if ok else ["It costs 5 dollars a month"])


async def exam(asker: ScriptedAsker) -> Results:
    return await run_exam(
        parts={"questions", "workflows"},
        questions=QUESTIONS,
        expectations=[
            WorkflowExpect.model_validate(
                {
                    "workflow": "cancel-booking",
                    "steps": [{"step": 1, "text": "Cancel Booking", "role": "menuitem"}],
                }
            )
        ],
        asker=asker,
        judge=FakeJudge(),
        client=client(),
        detector=None,
        screens_dir=Path("."),
        retries=1,
        delay_s=0.0,
    )


async def test_a_good_brain_passes_everything() -> None:
    results = await exam(ScriptedAsker(good=True))
    scores = {s.name: s.value for s in results.scores}
    assert scores == {
        "workflow_chosen": 1.0,
        "key_facts": 1.0,
        "groundedness": 1.0,
        "exact_labels": 1.0,
        "not_sure_correct": 1.0,
        "workflow_buttons": 1.0,
    }
    assert failed_measures(results, THRESHOLDS) == []


async def test_a_worse_brain_scores_lower_and_the_exam_fails() -> None:
    """The 'make the prompt worse on purpose' test: the score must drop."""
    results = await exam(ScriptedAsker(good=False))
    scores = {s.name: s.value for s in results.scores}
    assert scores["workflow_chosen"] == 0.0
    assert scores["key_facts"] == 0.0
    assert scores["groundedness"] == 0.0
    assert scores["exact_labels"] == 0.0  # "Magic" is in no tool result
    not_sure = scores["not_sure_correct"]
    assert (
        not_sure is not None and not_sure < 1.0
    )  # it invented an answer to the unanswerable question
    low = failed_measures(results, THRESHOLDS)
    assert {
        "workflow_chosen",
        "key_facts",
        "groundedness",
        "exact_labels",
        "not_sure_correct",
    } <= set(low)
    assert "workflow_buttons" not in low  # the notes themselves did not change


async def test_a_busy_service_is_retried_then_counted_as_no_answer() -> None:
    retried = await exam(ScriptedAsker(good=True, fail_first=True))
    assert all(r.error is None for r in retried.questions)

    class Dead(ScriptedAsker):
        async def ask(self, question: str) -> Answer:
            raise RuntimeError("down")

    dead = await exam(Dead(good=True))
    chosen = next(s for s in dead.scores if s.name == "workflow_chosen")
    assert (chosen.passed, chosen.unanswered, chosen.value) == (0, 1, None)  # not "wrong"
    assert "workflow_chosen" in failed_measures(dead, THRESHOLDS)  # nothing measured


async def test_a_task_button_that_drifted_is_caught() -> None:
    expect = WorkflowExpect.model_validate(
        {
            "workflow": "cancel-booking",
            "steps": [{"step": 1, "text": "Delete It", "role": "button"}],
        }
    )
    results = await run_exam(
        parts={"workflows"},
        questions=[],
        expectations=[expect],
        asker=ScriptedAsker(True),
        judge=FakeJudge(),
        client=client(),
        detector=None,
        screens_dir=Path("."),
    )
    assert results.buttons[0].ok is False
    assert failed_measures(results, THRESHOLDS) == ["workflow_buttons"]


async def test_report_lists_every_failure(tmp_path: Path) -> None:
    results = await exam(ScriptedAsker(good=False))
    meta = Meta("orvynpms", "groq:brain", "groq:judge", "gemini")
    table = render_table(results, THRESHOLDS)
    assert "FAIL" in table and "Right task chosen" in table
    text = render_markdown(results, THRESHOLDS, meta, date(2026, 12, 15))
    assert "### wf: How do I cancel a booking?" in text
    assert "Expected: open task cancel-booking" in text
    assert "Actual: It costs 5 dollars a month" in text
    assert "unsupported claims: It costs 5 dollars a month" in text
    path = write_report(tmp_path / "reports", text, date(2026, 12, 15))
    assert path.name == "2026-12-15.md" and path.read_text(encoding="utf-8") == text


async def test_a_clean_run_says_no_failures() -> None:
    results = await exam(ScriptedAsker(good=True))
    meta = Meta("p", "b", "j", "v")
    assert "No failures." in render_markdown(results, THRESHOLDS, meta, date(2026, 12, 15))
    assert json.dumps(render_table(results, THRESHOLDS))
