"""The plain-code rules that decide when Maya calls a person from the team."""

import pytest

from showpath_agent.handoff_rules import (
    NotAnsweredCounter,
    customer_trigger,
    is_continue,
    is_not_sure,
)


@pytest.mark.parametrize(
    "text",
    [
        "Can I talk to a human please?",
        "I want to speak with someone from your team",
        "Is there a real person I can talk to?",
        "Connect me to customer support",
        "Please call me",
        "मुझे किसी इंसान से बात करनी है",
        "എനിക്ക് ഒരു മനുഷ്യനോട് സംസാരിക്കണം",
    ],
)
def test_asking_for_a_person(text: str) -> None:
    assert customer_trigger(text) == "asked_for_person"


@pytest.mark.parametrize(
    "text",
    [
        "I want a refund of my subscription",
        "Please cancel my subscription",
        "I want to cancel our account",
        "You charged me twice this month",
        "I have a billing problem",
        "Can we renew our contract?",
        "मुझे रिफंड चाहिए",
        "എനിക്ക് റീഫണ്ട് വേണം",
    ],
)
def test_billing_refund_cancellation_contract(text: str) -> None:
    assert customer_trigger(text) == "sensitive_topic"


@pytest.mark.parametrize(
    "text",
    [
        "How do I refund a guest booking?",  # an Orvyn PMS screen: Maya teaches it
        "Where is the billing page?",
        "How do I cancel a reservation?",
        "Show me how to create an invoice",
        "How do I add a corporate contract rate?",
        "",
    ],
)
def test_product_questions_stay_with_maya(text: str) -> None:
    assert customer_trigger(text) is None


@pytest.mark.parametrize(
    "text",
    [
        "This is so frustrating",
        "This is useless, nothing works",
        "What a waste of my time",
        "I'm fed up with this",
        "यह बिल्कुल बेकार है",
        "എനിക്ക് മടുത്തു",
    ],
)
def test_frustration(text: str) -> None:
    assert customer_trigger(text) == "frustrated"


def test_asking_for_a_person_wins_over_other_rules() -> None:
    assert customer_trigger("This is useless, let me talk to a human") == "asked_for_person"


def test_two_not_sure_answers_in_a_row() -> None:
    counter = NotAnsweredCounter()
    assert not counter.on_reply("I'm not sure about that - I can connect you with our team.")
    assert counter.on_reply("Sorry, I don't know that one.")  # second in a row
    assert counter.count == 0  # starts again after calling


def test_a_real_answer_resets_the_count() -> None:
    counter = NotAnsweredCounter()
    counter.on_reply("I'm not sure about that.")
    counter.on_reply("Click Sales on the left, then New invoice.")
    assert not counter.on_reply("I'm not sure about that.")
    assert not counter.on_reply("")  # an empty reply changes nothing
    assert is_not_sure("मुझे पक्का नहीं पता") and is_not_sure("എനിക്ക് ഉറപ്പില്ല")


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Maya, please continue", True),
        ("Thanks. Maya, can you take over now?", True),
        ("Over to you, Maya", True),
        ("Let's continue with the invoice", False),  # no name: staff still talking
        ("Maya is great", False),
    ],
)
def test_handing_back_needs_the_name(text: str, expected: bool) -> None:
    assert is_continue(text) is expected
