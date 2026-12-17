"""The handoff desk: calling a person, letting them talk, and taking over again. Plain code.

States (also sent to the browser as the protocol "handoff" message):
  none -> requested   Maya asked for a person ("I'm bringing in someone from our team.")
  -> joined           a team member is in the room: Maya stops answering (captions continue)
  -> ended            the team member said "Maya, please continue", pressed the button, or left

While a team member is present and has not handed back, `quiet` is True. The agent checks it
before every reply (Maya.on_user_turn_completed raises StopResponse), before answering typed
chat, and before the GuideEngine speaks a hint.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from showpath_agent.handoff_rules import (
    NotAnsweredCounter,
    Reason,
    customer_trigger,
    is_continue,
)

log = logging.getLogger("showpath_agent")

DeskState = Literal["none", "requested", "joined", "ended"]
RequestReason = Reason | Literal["ai_tool"]

ASKING = "I'm bringing in someone from our team."
ASKING_NOTE = (
    "HANDOFF: you asked a person from the team to join. Tell the customer, in their language, "
    "in one short sentence: 'I'm bringing in someone from our team.' Then offer to keep helping "
    "while they wait."
)


@dataclass
class DeskOutputs:
    speak: Callable[[str, str], None]  # (exact English words, note for other languages)
    send_state: Callable[[DeskState, str | None], None]  # protocol message to the browser
    request: Callable[[RequestReason, str], None]  # ask the API (reason, last question)
    report: Callable[[Literal["joined", "ended"], str | None], None]  # tell the API
    interrupt: Callable[[], None]  # stop Maya mid-sentence


class HandoffDesk:
    def __init__(self, outputs: DeskOutputs) -> None:
        self._out = outputs
        self.state: DeskState = "none"
        self.staff: dict[str, str] = {}  # identity -> name of each team member in the room
        self.released = False  # the team member handed the talk back to Maya
        self.counter = NotAnsweredCounter()

    @property
    def quiet(self) -> bool:
        return bool(self.staff) and not self.released

    @property
    def waiting(self) -> bool:
        return self.state == "requested"

    # ---- asking for a person ----

    def request(self, reason: RequestReason, last_question: str, announce: bool = True) -> bool:
        """Ask for a person. False (nothing happens) if one is already asked for or present."""
        if self.state in ("requested", "joined") or self.staff:
            return False
        self.state = "requested"
        log.info("handoff requested: %s", reason)
        self._out.request(reason, last_question)
        self._out.send_state("requested", None)
        if announce:
            self._out.speak(ASKING, ASKING_NOTE)
        return True

    def on_customer_text(self, text: str) -> bool:
        """A finished customer line (spoken or typed). True = a person was asked for, so Maya
        must not also answer this line herself."""
        if self.quiet:
            return False
        reason = customer_trigger(text)
        return reason is not None and self.request(reason, text)

    def on_presenter_reply(self, reply: str, last_question: str) -> bool:
        """Maya finished a reply. Two "I'm not sure" in a row: ask for a person."""
        if self.quiet or self.state in ("requested", "joined"):
            return False
        if self.counter.on_reply(reply):
            return self.request("not_answered", last_question)
        return False

    # ---- a team member in the room ----

    def on_staff_joined(self, identity: str, name: str) -> None:
        first = not self.staff
        self.staff[identity] = name or "A teammate"
        if not first:
            return
        self.released = False
        self.state = "joined"
        self._out.interrupt()
        self._out.send_state("joined", self.staff[identity])
        self._out.report("joined", identity)
        who = self.staff[identity]
        self._out.speak(
            f"{who} from our team has joined. I'll let them take it from here.",
            f"STAFF_JOINED: {who} from the support team joined. In one short sentence, say they "
            "joined and that you will let them take it from here. Then stay quiet.",
        )

    def on_staff_text(self, identity: str, text: str) -> None:
        """What a team member said (their voice, turned into text)."""
        if identity in self.staff and not self.released and is_continue(text):
            self.release()

    def release(self) -> None:
        """The team member hands the talk back ("Maya, please continue" or the button)."""
        if not self.staff or self.released:
            return
        self.released = True
        self._finish()
        self._out.speak(
            "Thank you. I'm back. How can I help you next?",
            "BACK: the team member handed the meeting back to you. In one short sentence, thank "
            "them and ask the customer how you can help next.",
        )

    def on_staff_left(self, identity: str) -> None:
        name = self.staff.pop(identity, None)
        if name is None or self.staff:
            return
        was_quiet = not self.released
        self.released = False
        if was_quiet:
            self._finish()
            self._out.speak(
                "Thanks for waiting. I'm here again if you need anything else.",
                "BACK: the team member left. In one short sentence, say you are here again if "
                "the customer needs anything else.",
            )

    def _finish(self) -> None:
        self.state = "ended"
        self.counter = NotAnsweredCounter()
        self._out.send_state("ended", None)
        self._out.report("ended", None)
