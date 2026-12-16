from showpath_agent.evals.asker import Answer
from showpath_agent.evals.data import Thresholds
from showpath_agent.evals.runner import QuestionResult, Results
from showpath_agent.evals.scorers import Score
from showpath_agent.evals.worker import summarise, to_questions

THRESHOLDS = Thresholds(
    page_accuracy=0.9,
    workflow_chosen=0.85,
    key_facts=0.85,
    groundedness=0.85,
    not_sure_correct=0.9,
    workflow_buttons=1.0,
)
ITEMS = [{"id": "1", "question": "Wifi password?", "not_sure": True, "facts": []}]


def test_admin_questions_become_exam_questions() -> None:
    [question] = to_questions(ITEMS)
    assert question.should_say_not_sure and question.workflow is None


def test_an_unanswered_question_never_passes() -> None:
    [question] = to_questions(ITEMS)
    good = Results(
        questions=[QuestionResult(question, answer=Answer("I'm not sure.", []), not_sure_ok=True)],
        scores=[Score("not_sure_correct", 1, 1)],
    )
    assert summarise(good, THRESHOLDS)["passed"] is True
    busy = Results(
        questions=[QuestionResult(question, error="429")],
        scores=[Score("not_sure_correct", 0, 1, 1)],
    )
    summary = summarise(busy, THRESHOLDS)
    assert summary["passed"] is False and "no answer" in summary["failures"][0]
