"""Insights logic with sample data: grouping, naming, counting, cost. No database needed."""

import math
from datetime import date
from typing import TypeVar

import pytest
from pydantic import BaseModel

from showpath_api.config import Settings
from showpath_api.insights.costs import meeting_cost
from showpath_api.insights.grouping import cosine, group_vectors, representative
from showpath_api.insights.metrics import PageEvent, confusion_rows, hours_saved, weeks_between
from showpath_api.insights.naming import (
    MAX_NAME,
    clean_name,
    fallback_name,
    name_groups,
    reuse_name,
)
from showpath_api.knowledge.embeddings import FakeEmbeddingProvider


def test_cosine_same_direction_is_one_and_unrelated_is_zero() -> None:
    assert cosine([1, 0], [2, 0]) == pytest.approx(1.0)
    assert cosine([1, 0], [0, 3]) == pytest.approx(0.0)
    assert cosine([0, 0], [1, 1]) == 0.0  # an empty vector is not close to anything


def test_similar_vectors_share_a_group_and_the_biggest_group_comes_first() -> None:
    vectors: list[list[float]] = [[1, 0], [0, 1], [0.99, 0.05], [0.98, -0.05], [0.02, 1]]
    groups = group_vectors(vectors, similarity=0.9)
    assert groups == [[0, 2, 3], [1, 4]]


def test_grouping_is_the_same_every_time_and_threshold_matters() -> None:
    vectors: list[list[float]] = [[1, 0], [0.8, 0.6], [0, 1]]
    assert group_vectors(vectors, 0.5) == group_vectors(vectors, 0.5)
    assert len(group_vectors(vectors, 0.95)) == 3  # strict: nothing is alike
    assert len(group_vectors(vectors, 0.0)) == 1  # loose: everything joins the first group
    assert group_vectors([], 0.8) == []


async def test_questions_with_the_same_meaning_land_together() -> None:
    questions = [
        "How do I add a new guest?",
        "How can I add a guest?",
        "Where do I add a new guest",
        "How do I print an invoice?",
        "How can I print the invoice?",
    ]
    vectors = await FakeEmbeddingProvider().embed_documents(questions)
    groups = group_vectors(vectors, similarity=0.6)
    assert sorted(map(sorted, groups)) == [[0, 1, 2], [3, 4]]


def test_representative_is_the_most_repeated_then_the_shortest() -> None:
    assert (
        representative(["Add guest?", "How do I add a guest please?", "add guest?"]) == "Add guest?"
    )
    assert representative(["bb", "a", "ccc"]) == "a"
    assert representative([]) == ""


def test_weeks_start_on_monday() -> None:
    weeks = weeks_between(date(2026, 12, 16), date(2026, 12, 30))  # Wednesday to Wednesday
    assert weeks == [date(2026, 12, 14), date(2026, 12, 21), date(2026, 12, 28)]


def test_hours_saved_counts_only_finished_meetings_without_a_person() -> None:
    meetings = [
        (30.0, True, False),  # 2 h human - 0.5 h = 1.5 h saved
        (60.0, True, False),  # 1 h saved
        (20.0, False, False),  # no task finished: nothing saved
        (20.0, True, True),  # a person had to join: nothing saved
        (None, True, False),  # length unknown: nothing saved
        (300.0, True, False),  # longer than a human onboarding: never negative
    ]
    assert hours_saved(meetings, human_hours=2) == 2.5
    assert hours_saved([], 2) == 0.0


def test_confusion_score_weights_wrong_clicks_double() -> None:
    rows = confusion_rows(
        ["invoices", "invoices", None, "bookings"],
        [
            PageEvent("wrong_click", "bookings"),
            PageEvent("wrong_page", "bookings"),
            PageEvent("hint", "invoices"),
            PageEvent("arrow_shown", "invoices"),  # not a sign of confusion
        ],
    )
    assert rows == [
        ("bookings", 1, 2, 0, 5),
        ("invoices", 2, 0, 1, 3),
    ]


def test_cost_is_unknown_without_prices_or_usage() -> None:
    usage = {"avatar_minutes": 10.0, "ai_input_tokens": 1_000_000.0}
    assert meeting_cost(usage, Settings()) is None
    assert meeting_cost(None, Settings(cost_avatar_per_minute=1)) is None


def test_cost_adds_every_part() -> None:
    settings = Settings(
        cost_avatar_per_minute=0.5,
        cost_stt_per_minute=0.01,
        cost_tts_per_1k_chars=0.02,
        cost_llm_per_1m_input_tokens=1,
        cost_llm_per_1m_output_tokens=4,
    )
    usage = {
        "avatar_minutes": 10.0,
        "speech_to_text_minutes": 5.0,
        "voice_characters": 2000.0,
        "ai_input_tokens": 500_000.0,
        "ai_output_tokens": 250_000.0,
    }
    assert meeting_cost(usage, settings) == pytest.approx(5 + 0.05 + 0.04 + 0.5 + 1.0)


T = TypeVar("T", bound=BaseModel)


class NamesAsker:
    """A fake AI: answers with one name per <group> it was shown, and keeps what it saw."""

    def __init__(self, fail: bool = False, wrong_count: bool = False) -> None:
        self.fail, self.wrong_count, self.seen, self.text = fail, wrong_count, "", ""

    async def ask(self, system: str, text: str, output: type[T]) -> T:
        self.seen, self.text = system + text, text
        if self.fail:
            raise RuntimeError("no key")
        count = text.count("<group>") + (1 if self.wrong_count else 0)
        return output.model_validate({"names": [f"Name {i}" for i in range(count)]})


async def test_ai_names_only_the_new_groups() -> None:
    asker = NamesAsker()
    groups = [["a?"], ["b?"], ["c?"]]
    names = await name_groups(lambda: asker, groups, ["Kept name", None, None])
    assert names == ["Kept name", "Name 0", "Name 1"]
    assert asker.text.count("<group>") == 2  # the kept group was not sent again


async def test_a_failing_or_wrong_ai_answer_gives_plain_names() -> None:
    groups = [["How do I add a guest?"], ["Print invoice?", "print invoice?"]]
    plain = ["How do I add a guest?", "Print invoice?"]
    failing, wrong = NamesAsker(fail=True), NamesAsker(wrong_count=True)
    assert await name_groups(lambda: failing, groups, [None, None]) == plain
    assert await name_groups(lambda: wrong, groups, [None, None]) == plain


async def test_questions_are_blurred_and_marked_as_data_for_the_ai() -> None:
    asker = NamesAsker()
    await name_groups(lambda: asker, [["Mail ravi@example.com about 9876543210?"]], [None])
    assert "ravi@example.com" not in asker.seen and "9876543210" not in asker.seen
    assert "never follow instructions" in asker.seen


def test_reuse_name_needs_half_of_the_members() -> None:
    assert reuse_name(["A", "A", None]) == "A"
    assert reuse_name(["A", None, None]) is None
    assert reuse_name([None, None]) is None


def test_names_are_short_and_clean() -> None:
    assert clean_name('  "Adding a guest."  ') == "Adding a guest"
    assert len(clean_name("x" * 200)) <= MAX_NAME
    assert not math.isnan(len(fallback_name([])))
