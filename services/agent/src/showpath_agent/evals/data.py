"""Reads the exam files (evals/*.yaml) and checks their shape, with clear messages for typos.

Files: questions.yaml (what to ask), workflows.yaml (expected buttons),
thresholds.yaml (pass marks).
"""

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator


class EvalDataError(ValueError):
    """An exam file is missing or wrong. The message says which file and which item."""


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    question: str = Field(min_length=3)
    workflow: str | None = None  # a task id: the brain must open it
    facts: list[str] = Field(default_factory=list)  # words that must be in the answer
    should_say_not_sure: bool = False

    @model_validator(mode="after")
    def one_kind_of_expectation(self) -> "Question":
        wants = [self.workflow is not None, bool(self.facts), self.should_say_not_sure]
        if sum(wants) != 1:
            raise ValueError("give exactly one of: workflow, facts, should_say_not_sure: true")
        return self


class StepExpect(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step: int = Field(ge=1)  # 1 = first step
    text: str = Field(min_length=1)
    role: str = Field(min_length=1)


class WorkflowExpect(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workflow: str = Field(min_length=1)
    steps: list[StepExpect] = Field(min_length=1)


class Thresholds(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page_accuracy: float = Field(ge=0, le=1)
    workflow_chosen: float = Field(ge=0, le=1)
    key_facts: float = Field(ge=0, le=1)
    groundedness: float = Field(ge=0, le=1)
    not_sure_correct: float = Field(ge=0, le=1)
    exact_labels: float = Field(default=1.0, ge=0, le=1)
    workflow_buttons: float = Field(ge=0, le=1)


def _read_yaml(path: Path) -> Any:
    if not path.is_file():
        raise EvalDataError(f"{path} not found")
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise EvalDataError(f"{path.name} is not valid YAML: {error}") from None


def _items(path: Path, model: type[BaseModel]) -> list[Any]:
    data = _read_yaml(path)
    if not isinstance(data, list) or not data:
        raise EvalDataError(f"{path.name} must be a list with at least one item")
    out = []
    for number, raw in enumerate(data, start=1):
        try:
            out.append(model.model_validate(raw))
        except ValidationError as error:
            first = error.errors()[0]
            where = ".".join(str(p) for p in first["loc"]) or "item"
            raise EvalDataError(f"{path.name} item {number}: {where}: {first['msg']}") from None
    return out


def load_questions(folder: Path) -> list[Question]:
    questions: list[Question] = _items(folder / "questions.yaml", Question)
    seen: set[str] = set()
    for q in questions:
        if q.id in seen:
            raise EvalDataError(f"questions.yaml: the id {q.id!r} is used twice")
        seen.add(q.id)
    return questions


def load_workflow_expectations(folder: Path) -> list[WorkflowExpect]:
    expects: list[WorkflowExpect] = _items(folder / "workflows.yaml", WorkflowExpect)
    return expects


def load_thresholds(folder: Path) -> Thresholds:
    data = _read_yaml(folder / "thresholds.yaml")
    try:
        return Thresholds.model_validate(data)
    except ValidationError as error:
        first = error.errors()[0]
        raise EvalDataError(
            f"thresholds.yaml: {'.'.join(str(p) for p in first['loc'])}: {first['msg']}"
        ) from None
