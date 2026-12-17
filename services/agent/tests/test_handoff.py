"""The handoff desk: Maya asks for a person, stays quiet while staff talk, and takes over again."""

from dataclasses import dataclass, field

from showpath_agent.handoff import ASKING, DeskOutputs, HandoffDesk


@dataclass
class Record:
    spoken: list[str] = field(default_factory=list)
    states: list[tuple[str, str | None]] = field(default_factory=list)
    requests: list[tuple[str, str]] = field(default_factory=list)
    reports: list[tuple[str, str | None]] = field(default_factory=list)
    interrupts: int = 0

    def desk(self) -> HandoffDesk:
        def interrupt() -> None:
            self.interrupts += 1

        return HandoffDesk(
            DeskOutputs(
                speak=lambda words, note: self.spoken.append(words),
                send_state=lambda state, name: self.states.append((state, name)),
                request=lambda reason, question: self.requests.append((reason, question)),
                report=lambda state, identity: self.reports.append((state, identity)),
                interrupt=interrupt,
            )
        )


def test_asking_for_a_person_is_announced_once() -> None:
    rec = Record()
    desk = rec.desk()
    assert desk.on_customer_text("Can I talk to a human?")  # Maya must not answer this line
    assert rec.spoken == [ASKING] == ["I'm bringing in someone from our team."]
    assert rec.states == [("requested", None)]
    assert rec.requests == [("asked_for_person", "Can I talk to a human?")]
    assert not desk.on_customer_text("Hello? A real person please")  # already asked
    assert len(rec.requests) == 1
    assert not desk.quiet  # nobody joined yet: Maya keeps helping while they wait


def test_normal_questions_do_not_call_anyone() -> None:
    rec = Record()
    desk = rec.desk()
    assert not desk.on_customer_text("How do I create an invoice?")
    assert rec.requests == [] and rec.spoken == []


def test_two_unanswered_questions_call_a_person() -> None:
    rec = Record()
    desk = rec.desk()
    assert not desk.on_presenter_reply("I'm not sure about that.", "What is GSTR-9?")
    assert desk.on_presenter_reply("Sorry, I don't know.", "And GSTR-9C?")
    assert rec.requests == [("not_answered", "And GSTR-9C?")]


def test_the_ai_tool_asks_without_speaking_twice() -> None:
    rec = Record()
    desk = rec.desk()
    assert desk.request("ai_tool", "my account is locked", announce=False)
    assert rec.spoken == []  # the AI says the sentence itself after the tool
    assert not desk.request("ai_tool", "again", announce=False)


def test_ai_stays_quiet_while_staff_is_present() -> None:
    rec = Record()
    desk = rec.desk()
    desk.on_customer_text("I want a refund of my subscription")
    desk.on_staff_joined("staff-1", "Anu")
    assert desk.quiet
    assert rec.interrupts == 1  # Maya stops mid-sentence
    assert rec.states[-1] == ("joined", "Anu")
    assert rec.reports == [("joined", "staff-1")]
    assert rec.spoken[-1] == "Anu from our team has joined. I'll let them take it from here."
    spoken_before = len(rec.spoken)

    # While staff talk, nothing the customer says makes Maya speak or call again.
    assert not desk.on_customer_text("Can I talk to a human?")
    assert not desk.on_presenter_reply("I'm not sure.", "x")
    assert not desk.on_presenter_reply("I'm not sure.", "y")
    desk.on_staff_text("staff-1", "Let's continue with the refund form")  # no name: stays quiet
    assert desk.quiet and len(rec.spoken) == spoken_before
    assert len(rec.requests) == 1


def test_maya_please_continue_hands_back() -> None:
    rec = Record()
    desk = rec.desk()
    desk.on_staff_joined("staff-1", "Anu")
    desk.on_staff_text("staff-1", "Maya, please continue")
    assert not desk.quiet
    assert rec.states[-1] == ("ended", None)
    assert rec.reports[-1] == ("ended", None)
    assert rec.spoken[-1] == "Thank you. I'm back. How can I help you next?"
    desk.on_staff_text("staff-1", "Maya, please continue")  # saying it again changes nothing
    assert rec.reports.count(("ended", None)) == 1


def test_only_staff_words_can_hand_back() -> None:
    rec = Record()
    desk = rec.desk()
    desk.on_staff_joined("staff-1", "Anu")
    desk.on_staff_text("someone-else", "Maya, please continue")
    assert desk.quiet


def test_the_button_hands_back_too() -> None:
    rec = Record()
    desk = rec.desk()
    desk.on_staff_joined("staff-1", "Anu")
    desk.release()
    assert not desk.quiet and rec.states[-1] == ("ended", None)


def test_staff_leaving_hands_back() -> None:
    rec = Record()
    desk = rec.desk()
    desk.on_staff_joined("staff-1", "Anu")
    desk.on_staff_joined("staff-2", "Ben")  # a second team member: no second announcement
    assert rec.reports == [("joined", "staff-1")]
    desk.on_staff_left("staff-1")
    assert desk.quiet  # Ben is still there
    desk.on_staff_left("staff-2")
    assert not desk.quiet
    assert rec.states[-1] == ("ended", None)
    assert rec.spoken[-1] == "Thanks for waiting. I'm here again if you need anything else."


def test_after_a_handoff_a_new_one_can_start() -> None:
    rec = Record()
    desk = rec.desk()
    desk.on_customer_text("talk to a human")
    desk.on_staff_joined("staff-1", "Anu")
    desk.on_staff_left("staff-1")
    assert desk.on_customer_text("I want to speak to a real person again")
    assert len(rec.requests) == 2


def test_after_release_staff_leaving_is_silent() -> None:
    rec = Record()
    desk = rec.desk()
    desk.on_staff_joined("staff-1", "Anu")
    desk.release()
    spoken = len(rec.spoken)
    desk.on_staff_left("staff-1")
    assert len(rec.spoken) == spoken  # Maya already said she is back
    assert rec.reports.count(("ended", None)) == 1


async def test_maya_does_not_answer_while_held() -> None:
    """The real LiveKit hook: StopResponse stops the reply to this customer line."""
    import pytest
    from livekit.agents import StopResponse, llm

    from showpath_agent.agent import Maya

    held: list[str] = []

    def hold(text: str) -> bool:
        held.append(text)
        return text == "talk to a human"

    maya = Maya("be helpful", lambda _caption: None, tools=[], hold_reply=hold)
    ctx = llm.ChatContext.empty()
    with pytest.raises(StopResponse):
        await maya.on_user_turn_completed(
            ctx, llm.ChatMessage(role="user", content=["talk to a human"])
        )
    await maya.on_user_turn_completed(  # a normal question: no exception, Maya answers
        ctx, llm.ChatMessage(role="user", content=["how do I add a guest?"])
    )
    assert held == ["talk to a human", "how do I add a guest?"]
