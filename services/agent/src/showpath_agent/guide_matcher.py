"""ElementMatcher: which button on the page is the one the step talks about?

The step says what to look for (role + text + aria-label). The Helper's page.snapshot says what is
really on the page. We compare them with "almost the same text" (fuzzy) so small changes such as
"New Invoice" -> "New invoice +" still match. No AI is used: this is plain, repeatable code.

If the target is not found, we try the step's description (its narration): a button whose name
appears inside the sentence is probably the one ("Click Sales on the left" -> button "Sales").
Texts from the page are only compared here, never obeyed.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Literal

from showpath_protocol import ClickedElement, PageElement, StepTarget

# Roles that are all "something you can click". A link where a button was expected is a small
# difference, a checkbox where a button was expected is a bigger one.
_CLICK_FAMILY = {"button", "link", "menuitem", "tab", "option", "menuitemcheckbox", "menuitemradio"}
_NON_WORD = re.compile(r"[^\w]+", re.UNICODE)

# A name shorter than this is too vague to find inside a sentence (e.g. "OK", "+").
MIN_DESCRIPTION_NAME = 3
DESCRIPTION_CONFIDENCE = 0.6


def normalize(text: str | None) -> str:
    """Lower case, only letters and numbers, single spaces: "+ New  Invoice!" -> "new invoice"."""
    return _NON_WORD.sub(" ", (text or "").lower()).strip()


def similarity(a: str | None, b: str | None) -> float:
    """0 (nothing alike) to 1 (same) for two texts, ignoring case and punctuation."""
    left, right = normalize(a), normalize(b)
    if not left or not right:
        return 0.0
    if left == right:
        return 1.0
    ratio = SequenceMatcher(None, left, right).ratio()
    # One text fully inside the other ("new" in "new invoice") counts as a good, not perfect, match.
    if left in right or right in left:
        shorter, longer = sorted((left, right), key=len)
        ratio = max(ratio, 0.75 + 0.2 * len(shorter) / len(longer))
    return ratio


def role_score(wanted: str, found: str) -> float:
    if wanted == found:
        return 1.0
    if wanted in _CLICK_FAMILY and found in _CLICK_FAMILY:
        return 0.6
    return 0.0


@dataclass(frozen=True)
class MatchResult:
    element: PageElement | None
    confidence: float
    via: Literal["target", "description", "none"]

    @property
    def found(self) -> bool:
        return self.element is not None


NO_MATCH = MatchResult(element=None, confidence=0.0, via="none")


def name_similarity(target: StepTarget, text: str | None, aria_label: str | None) -> float:
    """How alike the target's text / aria-label are to an element's text / aria-label."""
    wanted = [value for value in (target.text, target.aria_label) if value]
    found = [value for value in (text, aria_label) if value]
    return max((similarity(w, f) for w in wanted for f in found), default=0.0)


def score_element(target: StepTarget, element: PageElement) -> float:
    """0 to 1. The name counts most (85%), the role a little (15%)."""
    name = name_similarity(target, element.text, element.aria_label)
    return 0.85 * name + 0.15 * role_score(target.role, element.role)


def match_target(
    target: StepTarget,
    elements: Sequence[PageElement],
    narration: str = "",
    threshold: float = 0.7,
) -> MatchResult:
    """Best element for the target, or (below `threshold`) the best one named in the narration."""
    best: PageElement | None = None
    best_score = 0.0
    for element in elements:
        score = score_element(target, element)
        if score > best_score:  # on a tie the first element on the page wins
            best, best_score = element, score
    if best is not None and best_score >= threshold:
        return MatchResult(best, round(best_score, 3), "target")
    return match_description(narration, elements)


def match_description(narration: str, elements: Sequence[PageElement]) -> MatchResult:
    """The element whose name appears inside the step's sentence (the longest name wins)."""
    sentence = f" {normalize(narration)} "
    best: PageElement | None = None
    best_len = 0
    for element in elements:
        for name in (element.text, element.aria_label):
            clean = normalize(name)
            long_enough = len(clean) >= MIN_DESCRIPTION_NAME and len(clean) > best_len
            if long_enough and f" {clean} " in sentence:
                best, best_len = element, len(clean)
    if best is None:
        return NO_MATCH
    return MatchResult(best, DESCRIPTION_CONFIDENCE, "description")


def is_same_click(
    clicked: ClickedElement, expected: PageElement | None, target: StepTarget, threshold: float
) -> bool:
    """Did the customer click the element we pointed at?"""
    if expected is not None and clicked.id == expected.id:
        return True
    names = [expected.text, expected.aria_label] if expected is not None else []
    if any(similarity(clicked.text, name) >= 0.85 for name in names if name):
        return True
    return name_similarity(target, clicked.text, None) >= threshold + 0.1
