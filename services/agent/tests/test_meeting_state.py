import json

import pytest

from showpath_agent.meeting_state import MAX_RECENT_TURNS, BadMetadataError, MeetingState

MEETING = "c4607c74-114a-46a9-8bff-383d0b433b1e"
PRODUCT = "d054ac0b-fab8-4cd7-8bed-4c8969a022a0"


def test_reads_the_api_dispatch_metadata() -> None:
    raw = json.dumps(
        {"meeting_id": MEETING, "product_id": PRODUCT, "language": "hi", "role": "accountant"}
    )
    state = MeetingState.from_metadata(raw)
    assert (state.meeting_id, state.product_id) == (MEETING, PRODUCT)
    assert (state.language, state.role) == ("hi", "accountant")
    assert state.handoff_state == "none"
    assert state.recent_turns == []


def test_language_and_role_are_optional() -> None:
    state = MeetingState.from_metadata(json.dumps({"meeting_id": MEETING, "product_id": PRODUCT}))
    assert (state.language, state.role) == ("en", None)


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "not json",
        json.dumps({"meeting_id": "x", "product_id": PRODUCT}),
        json.dumps({"meeting_id": MEETING, "product_id": PRODUCT, "language": "fr"}),
    ],
)
def test_bad_metadata_is_rejected(raw: str) -> None:
    with pytest.raises(BadMetadataError):
        MeetingState.from_metadata(raw)


def test_keeps_only_recent_turns_and_skips_empty_lines() -> None:
    state = MeetingState(meeting_id=MEETING, product_id=PRODUCT)
    state.add_turn("customer", "   ")
    assert state.recent_turns == []
    for i in range(MAX_RECENT_TURNS + 5):
        state.add_turn("maya" if i % 2 else "customer", f"line {i}")
    assert len(state.recent_turns) == MAX_RECENT_TURNS
    assert state.recent_turns[-1].text == f"line {MAX_RECENT_TURNS + 4}"


def test_company_id_is_optional_and_goes_into_the_log_fields() -> None:
    import json

    company = "4760cbc2-6ac3-49d9-8381-d727db2d8f93"
    new = {"meeting_id": MEETING, "product_id": PRODUCT, "company_id": company}
    state = MeetingState.from_metadata(json.dumps(new))
    assert state.company_id == company
    assert state.log_fields() == {"meeting_id": MEETING, "company_id": company}
    old = MeetingState.from_metadata(json.dumps({"meeting_id": MEETING, "product_id": PRODUCT}))
    assert old.company_id is None
    assert old.log_fields() == {"meeting_id": MEETING}
