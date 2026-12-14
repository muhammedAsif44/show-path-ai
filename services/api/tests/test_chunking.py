from showpath_api.knowledge.chunking import CHARS_PER_TOKEN, MAX_TOKENS, chunk_sections
from showpath_api.knowledge.parsing import Section

LIMIT = MAX_TOKENS * CHARS_PER_TOKEN


def test_small_sections_stay_whole_and_keep_their_heading() -> None:
    drafts = chunk_sections(
        [Section("Invoices", "Short text."), Section("Payments", "Also short.")]
    )
    assert [(d.heading, d.text, d.position) for d in drafts] == [
        ("Invoices", "Short text.", 0),
        ("Payments", "Also short.", 1),
    ]


def test_never_mixes_two_headings_in_one_chunk() -> None:
    drafts = chunk_sections([Section("A", "alpha"), Section("B", "beta")])
    assert all(d.text in ("alpha", "beta") for d in drafts)


def test_numbered_steps_stay_together() -> None:
    steps = "\n".join(f"{i}. Step number {i} of creating an invoice." for i in range(1, 12))
    text = "Intro paragraph.\n\n" + steps + "\n\nAfter the steps."
    drafts = chunk_sections([Section("Create invoice", text)])
    holding = [d for d in drafts if "1. Step number 1" in d.text]
    assert len(holding) == 1 and "11. Step number 11" in holding[0].text


def test_long_text_is_split_below_the_limit_at_sentence_ends() -> None:
    sentence = "Orvyn PMS keeps every invoice in one list so you can find it later. "
    drafts = chunk_sections([Section("Long", sentence * 300)])
    assert len(drafts) > 1
    assert all(len(d.text) <= LIMIT for d in drafts)
    assert all(d.text.rstrip().endswith(".") for d in drafts[:-1])
    assert [d.position for d in drafts] == list(range(len(drafts)))


def test_one_giant_sentence_is_still_cut() -> None:
    drafts = chunk_sections([Section(None, "x" * (LIMIT * 2 + 10))])
    assert len(drafts) == 3 and all(len(d.text) <= LIMIT for d in drafts)
