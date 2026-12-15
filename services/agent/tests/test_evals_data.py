import json
from pathlib import Path

import pytest

from showpath_agent.evals.data import (
    EvalDataError,
    load_questions,
    load_thresholds,
    load_workflow_expectations,
)

EVALS = Path(__file__).resolve().parents[3] / "evals"
SEED = EVALS / "seed" / "orvynpms" / "workflows.json"


def test_the_shipped_exam_files_load() -> None:
    questions = load_questions(EVALS)
    assert len(questions) >= 30
    kinds = {"workflow": 0, "facts": 0, "not_sure": 0}
    for q in questions:
        kinds["workflow" if q.workflow else "facts" if q.facts else "not_sure"] += 1
    assert all(count >= 5 for count in kinds.values())  # a real mix, not only one kind
    assert load_thresholds(EVALS).page_accuracy == 0.90


def test_every_question_points_at_a_task_that_exists() -> None:
    tasks = {w["id"] for w in json.loads(SEED.read_text(encoding="utf-8"))["items"]}
    for q in load_questions(EVALS):
        if q.workflow:
            assert q.workflow in tasks, f"{q.id}: no task {q.workflow!r} in workflows.json"
    for expect in load_workflow_expectations(EVALS):
        assert expect.workflow in tasks


def test_expected_buttons_match_the_seed_notes_exactly() -> None:
    """workflows.yaml is the exam; workflows.json is the notes. A drift between them fails here."""
    seed = {w["id"]: w for w in json.loads(SEED.read_text(encoding="utf-8"))["items"]}
    for expect in load_workflow_expectations(EVALS):
        steps = seed[expect.workflow]["steps"]
        for item in expect.steps:
            target = steps[item.step - 1]["target"]
            assert (target["text"], target["role"]) == (item.text, item.role), (
                f"{expect.workflow} step {item.step}"
            )


def write(folder: Path, name: str, text: str) -> None:
    (folder / name).write_text(text, encoding="utf-8")


@pytest.mark.parametrize(
    ("yaml_text", "message"),
    [
        ("- {id: a, question: 'Hello there?'}", "exactly one of"),
        (
            "- {id: a, question: 'Hello there?', workflow: x, should_say_not_sure: true}",
            "exactly one",
        ),
        ("- {id: a, question: 'Hello there?', workflw: x}", "workflw"),
        ("- {id: a, question: 'Hi', workflow: x}", "question"),
        (
            "- {id: a, question: 'Hello there?', workflow: x}\n"
            "- {id: a, question: 'Other one?', workflow: y}",
            "used twice",
        ),
        ("not a list", "must be a list"),
        ("- [unclosed", "not valid YAML"),
    ],
)
def test_mistakes_in_questions_give_clear_messages(
    tmp_path: Path, yaml_text: str, message: str
) -> None:
    write(tmp_path, "questions.yaml", yaml_text)
    with pytest.raises(EvalDataError, match=message):
        load_questions(tmp_path)


def test_missing_file_and_bad_thresholds(tmp_path: Path) -> None:
    with pytest.raises(EvalDataError, match="not found"):
        load_questions(tmp_path)
    write(tmp_path, "thresholds.yaml", "page_accuracy: 1.5\n")
    with pytest.raises(EvalDataError, match="thresholds.yaml"):
        load_thresholds(tmp_path)
