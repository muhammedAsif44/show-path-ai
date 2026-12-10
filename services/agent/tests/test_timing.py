from showpath_agent.timing import TimingTracker, TurnTiming, summary


def test_collects_one_turn_from_the_pieces_livekit_sends() -> None:
    tracker = TimingTracker()
    tracker.on_user_metrics({"end_of_turn_delay": 0.42, "transcription_delay": 0.1})
    tracker.on_llm_tokens(800, 20)
    tracker.on_llm_tokens(12, 4)
    record = tracker.on_assistant_metrics(
        {"llm_node_ttft": 0.71, "tts_node_ttfb": 0.28, "e2e_latency": 1.52}
    )
    assert (record.end_of_turn, record.llm_first, record.tts_first, record.total) == (
        0.42,
        0.71,
        0.28,
        1.52,
    )
    assert (record.prompt_tokens, record.completion_tokens) == (812, 24)
    assert tracker.turns == 1


def test_the_next_turn_starts_empty() -> None:
    tracker = TimingTracker()
    tracker.on_llm_tokens(5, 5)
    tracker.on_assistant_metrics({})
    record = tracker.on_assistant_metrics(None)
    assert record == TurnTiming()
    assert tracker.turns == 2


def test_summary_line_and_missing_numbers() -> None:
    line = summary(
        3,
        TurnTiming(
            end_of_turn=0.42,
            llm_first=0.71,
            tts_first=None,
            total=1.5,
            prompt_tokens=812,
            completion_tokens=24,
        ),
    )
    assert line == (
        "turn 3 | end of turn 0.42s | Claude first word 0.71s | first audio -"
        " | total 1.50s | tokens 812+24"
    )


def test_ignores_values_that_are_not_numbers() -> None:
    tracker = TimingTracker()
    tracker.on_user_metrics({"end_of_turn_delay": "soon"})
    assert tracker.on_assistant_metrics({"llm_node_ttft": None}).end_of_turn is None
