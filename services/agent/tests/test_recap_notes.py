"""Questions and short answers for the recap: real questions only, blurred, short."""

from showpath_agent.recap_notes import MAX_PAIRS, QaLog, is_question, short_answer


def test_only_real_questions_with_their_answer() -> None:
    log = QaLog()
    log.customer("yes")
    log.presenter("Great, let's start.")
    log.customer("How do I add a guest to booking 45678?")
    log.presenter("Open Front desk. Then press New Booking. Then fill in the name.")
    log.presenter("A second line is not an answer to anything.")
    assert log.payload() == [
        {
            "question": "How do I add a guest to booking [number]?",
            "answer": "Open Front desk. Then press New Booking.",
            "answered": True,
        }
    ]


def test_blur_email_and_limit() -> None:
    log = QaLog()
    for n in range(MAX_PAIRS + 5):
        log.customer(f"Can you send it to ravi{n}@example.com please?")
        log.presenter("Yes.")
    assert len(log.pairs) == MAX_PAIRS
    assert "[email]" in log.pairs[0][0] and "@" not in log.pairs[0][0]


def test_question_rules() -> None:
    assert is_question("Where is it?") and is_question("what does the cash book show")
    assert not is_question("okay thanks") and not is_question("I clicked it now")
    assert short_answer("One. Two! Three?") == "One. Two!"


def test_page_and_unanswered_are_kept_for_insights() -> None:
    log = QaLog()
    log.customer("How do I export to Tally?", page="invoices")
    log.presenter("I am not sure about that. I can bring in someone from our team.")
    log.customer("How do I print an invoice?")
    log.presenter("Press Print at the top right.")
    assert log.payload() == [
        {
            "question": "How do I export to Tally?",
            "answer": "I am not sure about that. I can bring in someone from our team.",
            "answered": False,
            "page": "invoices",
        },
        {
            "question": "How do I print an invoice?",
            "answer": "Press Print at the top right.",
            "answered": True,
        },
    ]
