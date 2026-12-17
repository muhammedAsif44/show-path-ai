"""The meeting text is sent in batches and never lost when one send fails."""

from showpath_agent.messaging import accept_from_staff, build_caption, build_handoff, encode
from showpath_agent.transcript import MAX_WAITING, Transcript


class Sender:
    def __init__(self) -> None:
        self.batches: list[list[dict[str, object]]] = []
        self.fail = False

    async def __call__(self, lines: list[dict[str, object]]) -> None:
        if self.fail:
            raise RuntimeError("API down")
        self.batches.append(lines)


async def test_lines_are_sent_and_kept_on_failure() -> None:
    sender = Sender()
    transcript = Transcript(sender, clock=lambda: 1765900000.0)
    transcript.add("customer", "Ravi", "  How do   I refund?  ")
    transcript.add("presenter", "Maya", "")  # empty lines are skipped
    transcript.add("staff", "Anu", "Open Billing.")
    sender.fail = True
    assert await transcript.flush() == 0
    assert len(transcript.waiting) == 2  # kept for the next try
    sender.fail = False
    assert await transcript.flush() == 2
    assert sender.batches[0][0] == {
        "speaker": "customer",
        "name": "Ravi",
        "text": "How do I refund?",
        "at_ms": 1765900000000,
    }
    assert await transcript.flush() == 0  # nothing left


def test_memory_has_a_limit() -> None:
    transcript = Transcript(Sender())
    for n in range(MAX_WAITING + 50):
        transcript.add("customer", "Ravi", f"line {n}")
    assert len(transcript.waiting) == MAX_WAITING
    assert transcript.waiting[0].text == "line 50"  # the oldest were dropped
    assert transcript.full


def test_staff_captions_and_handoff_messages_follow_the_protocol() -> None:
    caption = build_caption("Refunds are under Billing.", "en", True, "staff")
    assert caption.speaker == "staff"
    assert build_caption("Hello", "en", True).speaker is None  # missing = Maya
    joined = build_handoff("joined", "Anu")
    assert (joined.state, joined.staff_name) == ("joined", "Anu")
    assert build_handoff("requested").staff_name is None


def test_staff_browser_may_only_send_the_release() -> None:
    release = encode(build_handoff("ended")).replace(b'"handoff"', b'"staff.release"')
    release = release.replace(b',"state":"ended"', b"")
    assert accept_from_staff(release, "showpath.v1") is not None
    assert accept_from_staff(release, "other.topic") is None
    chat = b'{"v":1,"id":"6f1c2b9e-3d4a-4b5c-8d6e-7f8091a2b314","ts":1,"type":"chat","text":"hi"}'
    assert accept_from_staff(chat, "showpath.v1") is None
