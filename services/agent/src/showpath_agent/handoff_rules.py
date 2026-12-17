"""When should Maya call a person from the team? Plain rules, no AI (so tests can check them).

1. The customer asks for a person ("can I talk to a human?").
2. Maya could not answer two questions in a row ("I'm not sure ...").
3. The customer sounds frustrated (angry words; we only see words, not the tone of voice).
4. The topic is the customer's own billing, refund, cancellation or contract.

Rule 4 is narrow on purpose: Orvyn PMS itself has billing and refund SCREENS. "How do I refund
a guest?" is a product question Maya can teach. "I want a refund of my subscription" is not.

English, Malayalam and Hindi words are checked. Text is lower-cased first. Screen text never
comes here: only what the customer said or typed.
"""

import re
from typing import Literal

Reason = Literal["asked_for_person", "not_answered", "frustrated", "sensitive_topic"]


def _any(*patterns: str) -> re.Pattern[str]:
    return re.compile("|".join(f"(?:{p})" for p in patterns), re.IGNORECASE)


ASKS_FOR_PERSON = _any(
    r"\b(talk|speak|chat)\s+(to|with)\s+(a|an|some|the|your)?\s*"
    r"(human|person|someone|somebody|agent|executive|support|team|manager|real)",
    r"\b(real|actual|live)\s+(person|human|agent)",
    r"\bhuman\s+(agent|being|support|help)",
    r"\b(connect|transfer|put)\s+me\s+(to|with|through)",
    r"\bcustomer\s+(care|support|service)\b",
    r"\bsomeone\s+from\s+(your|the)\s+team",
    r"\bcall\s+me\b",
    r"\bnot\s+a\s+(bot|robot|machine)",
    # Hindi: "kisi insaan se baat", "insaan", "asli vyakti"
    r"इंसान|किसी\s*व्यक्ति|असली\s*व्यक्ति|किसी\s*से\s*बात",
    r"\binsaan\b|\bkisi\s+(se|aadmi)\s+baat",
    # Malayalam: "oru aalode samsarikkanam", "manushyan"
    r"മനുഷ്യ|ആളോട്\s*സംസാരിക്ക|ആരെങ്കിലും\s*സംസാരിക്ക",
)

SENSITIVE_TOPIC = _any(
    r"\b(refund|money\s+back)\b.{0,40}\b(my|our|me|us)\b",
    r"\b(my|our)\b.{0,30}\b(refund|money\s+back)\b",
    r"\bcancel(l?ing|l?ation)?\b.{0,30}\b(my|our)\s+(subscription|account|plan|contract|licen[cs]e)",
    r"\b(my|our)\s+(subscription|contract|licen[cs]e)\b",
    r"\bcontract\s+with\s+(you|orvyn|showpath)\b|\b(renew|end|break)\s+(my|our|the)\s+contract",
    r"\b(my|our)\s+(bill|billing|invoice)\s+(from\s+you|is\s+wrong|issue|problem)",
    r"\b(billing|payment)\s+(issue|problem|question|dispute)",
    r"\b(you|you\s+guys|orvyn)\s+(charged|billed|overcharged)",
    r"\b(overcharged|double\s+charged|charged\s+twice|wrong\s+charge)",
    r"\bpricing\s+(plan|question)|\bhow\s+much\s+(do|does)\s+(you|it|orvyn)\s+cost",
    # Hindi: refund (रिफंड / paise wapas), subscription (सदस्यता), contract (अनुबंध)
    r"रिफंड|पैसे\s*वापस|सदस्यता\s*रद्द|अनुबंध|कॉन्ट्रैक्ट",
    # Malayalam: refund (റീഫണ്ട് / പണം തിരികെ), contract (കരാർ), cancel subscription
    r"റീഫണ്ട്|പണം\s*തിരികെ|കരാർ|സബ്സ്ക്രിപ്ഷൻ\s*റദ്ദാക്ക",
)

FRUSTRATED = _any(
    r"\bfrustrat",
    r"\b(so|very|really)\s+(annoy|angry|upset|irritat)",
    r"\bannoying\b|\bfed\s+up\b|\bsick\s+of\b",
    r"\buseless\b|\bwaste\s+of\s+(my\s+)?time\b|\bridiculous\b|\bterrible\b|\bpathetic\b",
    r"\bnothing\s+(works|is\s+working)\b|\bstill\s+not\s+working\b",
    r"\bthis\s+is\s+(stupid|rubbish|nonsense|crazy)\b",
    r"\bwhy\s+(is|does)\s+(this|it)\s+(so\s+)?(hard|difficult|complicated)\b",
    # Hindi: bekaar (useless), pareshaan (troubled), gussa (anger), tang aa gaya (fed up)
    r"बेकार|परेशान|गुस्सा|तंग\s*आ\s*गया|\bbekaar\b|\bpareshaan\b",
    # Malayalam: maduthu (fed up), deshyam (anger), prayojanamilla (useless)
    r"മടുത്തു|ദേഷ്യം|പ്രയോജനമില്ല|ഉപയോഗമില്ല",
)

NOT_SURE = _any(
    r"\bnot\s+sure\b",
    r"\bi\s+(do\s+not|don't|dont)\s+know\b",
    r"\b(do\s+not|don't)\s+have\s+(that|this|any)\s+(information|detail)",
    r"\bcould\s*n[o']?t\s+find\b|\bcannot\s+find\b|\bcan't\s+find\b",
    r"पक्का\s*नहीं|मुझे\s*नहीं\s*पता|जानकारी\s*नहीं",
    r"ഉറപ്പില്ല|അറിയില്ല",
)

# "Maya, please continue" (and close variants). The name must be there, so staff talking to the
# customer about "continuing" never hands the meeting back by mistake.
CONTINUE = _any(
    r"\bmaya\b.{0,25}\b(continue|carry\s+on|take\s+over|go\s+ahead|back\s+to\s+you|your\s+turn)",
    r"\b(continue|carry\s+on|take\s+over|over\s+to\s+you)\b.{0,15}\bmaya\b",
    r"माया.{0,20}(जारी|आगे)",
    r"മായ.{0,20}(തുടര|ഏറ്റെടുക്ക)",
)


def customer_trigger(text: str) -> Reason | None:
    """The first rule a customer line matches, most important first."""
    if not text.strip():
        return None
    if ASKS_FOR_PERSON.search(text):
        return "asked_for_person"
    if SENSITIVE_TOPIC.search(text):
        return "sensitive_topic"
    if FRUSTRATED.search(text):
        return "frustrated"
    return None


def is_not_sure(reply: str) -> bool:
    return bool(NOT_SURE.search(reply))


def is_continue(text: str) -> bool:
    return bool(CONTINUE.search(text))


class NotAnsweredCounter:
    """Counts Maya's "I'm not sure" replies in a row. Any real answer starts the count again."""

    def __init__(self, limit: int = 2) -> None:
        self.limit = limit
        self.count = 0

    def on_reply(self, reply: str) -> bool:
        """True when the limit is reached (then the count starts again)."""
        if not reply.strip():
            return False
        if not is_not_sure(reply):
            self.count = 0
            return False
        self.count += 1
        if self.count >= self.limit:
            self.count = 0
            return True
        return False
