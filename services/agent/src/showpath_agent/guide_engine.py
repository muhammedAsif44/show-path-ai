"""GuideEngine: walks a customer through one task, step by step, like a car GPS.

    point at the next button -> wait for the click -> check -> next step -> ... -> done

IMPORTANT: this is plain, repeatable code. There is NO AI in here. The engine decides WHERE to
point and WHEN a step is finished. The AI (Maya) only decides HOW TO SAY things: the engine hands it
short "notes" (for example "the customer is on the wrong page") and Maya puts them in her own words.

A state machine is something that is always in exactly one state and can only move along fixed
arrows. That keeps the order of events safe:

    idle -> step_active -> waiting_click -> checking -> step_active (next step)
                |               |              |   \\-> idle (task done)
                |               |              \\-> waiting_click (wrong click, same step)
                |               \\-> wrong_page -> step_active (customer came back)
                \\-> paused (button missing, helper lost, or paused on purpose)

The engine never touches the network or LiveKit. Everything it does goes out through
`GuideOutputs` (small functions the agent provides), and time comes from an injected clock, so tests
can replay recorded event sequences without waiting.

Data from the page (button names, page text) is only compared, never obeyed (golden rule 4), and
raw page text is never put into a note for the AI.
"""

import asyncio
import re
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

from showpath_protocol import (
    AnyMessage,
    ArrowTarget,
    ClickedElement,
    PageElement,
    StepTarget,
    Workflow,
    WorkflowStep,
)

from showpath_agent.guide_matcher import MatchResult, is_same_click, match_target
from showpath_agent.messaging import build_arrow_clear, build_arrow_show, build_status
from showpath_agent.practice import ARROW, FULL, TIP, HintLadder
from showpath_agent.video_arrow import Box, VideoMatch, boxes_close

MAX_LABEL = 40
FIELD_ROLES = {"textbox", "searchbox", "combobox", "spinbutton"}
# The Helper reports the screen when it changes. No report for this long: we are blind.
SCREEN_STALE_S = 90.0


class GuideState(StrEnum):
    IDLE = "idle"
    STEP_ACTIVE = "step_active"
    WAITING_CLICK = "waiting_click"
    CHECKING = "checking"
    WRONG_PAGE = "wrong_page"
    PAUSED = "paused"


@dataclass(frozen=True)
class GuideConfig:
    """The knobs (all in seconds, see services/agent/.env.example)."""

    match_threshold: float = 0.7
    optional_wait_s: float = 3.0
    missing_wait_s: float = 5.0
    settle_s: float = 2.0
    wrong_page_confirm_s: float = 1.5
    note_gap_s: float = 8.0
    # Video mode: how soon to look again for a button that OCR did not find.
    video_retry_s: float = 1.5
    # "Now you try" practice: no progress for this long -> next hint level.
    practice_hint_s: float = 20.0
    practice_wrong_page_hint_s: float = 10.0
    # Outside practice: offer help after a long quiet time, or after this many wrong clicks.
    silence_help_s: float = 45.0
    wrong_clicks_help: int = 3


@dataclass(frozen=True)
class GuideOutputs:
    """Everything the engine can do to the outside world. The agent (or a test) provides these."""

    send: Callable[[AnyMessage], None]  # a protocol message to the browser (arrow, status)
    say: Callable[[str], None]  # exact words to speak (the step's narration from the knowledge)
    notify: Callable[[str], None]  # a short note for Maya to put into her own words
    record: Callable[
        [str, str | None, str | None, str | None], None
    ]  # kind, workflow, step, detail
    alert: Callable[[str, str, str], None]  # workflow key, step id, reason (admin step alert)
    progress: Callable[[str | None, str | None], None]  # workflow key, step id (MeetingState)
    # Video mode (no Helper): find a button on the shared picture. The answer comes back later
    # through GuideEngine.on_video_match(token, match). None = video mode is not available.
    locate: Callable[[StepTarget, int], None] | None = None
    video_ready: Callable[[], bool] | None = None  # is a screen being shared?
    # A task was finished: (workflow key, was it practice). Returns True if the caller speaks
    # about it (the learning plan), so the engine stays quiet.
    finished: Callable[[str, bool], bool] | None = None


def short_label(narration: str, fallback: str) -> str:
    """The words next to the arrow: the first sentence of the narration if it is short."""
    first = re.split(r"(?<=[.!?])\s", narration.strip())[0].rstrip(".!?").strip()
    if 0 < len(first) <= MAX_LABEL:
        return first
    return f"Click {fallback}".strip()[:MAX_LABEL]


class GuideEngine:
    def __init__(
        self,
        outputs: GuideOutputs,
        config: GuideConfig,
        clock: Callable[[], float],
        page_titles: dict[str, str] | None = None,
    ) -> None:
        self._out = outputs
        self._cfg = config
        self._clock = clock
        self._titles = page_titles or {}

        self._state = GuideState.IDLE
        self._workflow: Workflow | None = None
        self._index = 0
        self._language = "en"
        self._menus: dict[str, list[str]] = {}

        # What the Helper last told us about the page.
        self._elements: list[PageElement] = []
        self._page_id: str | None = None
        self._screen_at: float | None = None
        # None = no word from the Helper yet; True / False = what its status messages said.
        self._helper_ok: bool | None = None

        self._matched: MatchResult | None = None
        self._arrow_step: str | None = None  # step id the visible arrow belongs to
        self._arrow_mode: Literal["dom", "video"] | None = None
        self._said_step: str | None = None  # narration already spoken for this step

        # Video mode (no Helper): where the arrow sits on the picture and what we are checking.
        self._video_box: Box | None = None
        self._locating: tuple[int, str, str] | None = None  # token, step id, "show" | "verify"
        self._locate_token = 0
        self._last_locate_fail = -1e9
        self._video_verify_pending = False
        self._video_changed_at = 0.0
        self._verify_misses = 0
        self._video_retry_at: float | None = None
        self._awaiting_screen = False  # a click or page change happened: wait for the new screen
        self._settle_since = 0.0
        self._missing_since: float | None = None
        self._wrong_since: float | None = None
        self._alerted_step: str | None = None
        self._pause_reason: str | None = None
        self._last_note: dict[str, float] = {}

        # "Now you try": the customer does the task alone; help comes up a ladder of hints.
        self._practice = False
        self._ladder: HintLadder | None = None
        self._wrong_clicks = 0
        self._last_activity = clock()
        self._silence_offered = False

        # A single arrow outside a workflow (the show_arrow / wait_for_click tools).
        self._adhoc: tuple[str, PageElement] | None = None
        self._adhoc_future: asyncio.Future[bool] | None = None

    # ------------------------------------------------------------------ read-only views

    @property
    def practising(self) -> bool:
        return self._practice and self.active

    @property
    def hint_level(self) -> int:
        return self._ladder.level if self._ladder else 0

    @property
    def state(self) -> GuideState:
        return self._state

    @property
    def active(self) -> bool:
        return self._state is not GuideState.IDLE

    @property
    def waiting(self) -> bool:
        return self._state is GuideState.WAITING_CLICK

    @property
    def workflow_key(self) -> str | None:
        return self._workflow.id if self._workflow else None

    @property
    def step(self) -> WorkflowStep | None:
        if self._workflow is None or self._index >= len(self._workflow.steps):
            return None
        return self._workflow.steps[self._index]

    @property
    def elements(self) -> list[PageElement]:
        return list(self._elements)

    @property
    def dom_ready(self) -> bool:
        """The Helper extension is working: arrows are drawn on the real page."""
        if self._screen_at is None or self._helper_ok is False:
            return False
        if self._helper_ok is True:
            return True  # a quiet page sends no new screens, that is fine
        return self._clock() - self._screen_at < SCREEN_STALE_S

    @property
    def video_ready(self) -> bool:
        """No Helper, but a screen is shared: arrows can be drawn over the shared-screen video."""
        return self._out.video_ready is not None and self._out.video_ready()

    @property
    def mode(self) -> Literal["dom", "video"] | None:
        """How arrows are shown right now. The Helper (dom) is always preferred."""
        if self.dom_ready:
            return "dom"
        return "video" if self.video_ready else None

    @property
    def can_point(self) -> bool:
        return self.mode is not None

    def set_page_titles(self, titles: dict[str, str]) -> None:
        self._titles = titles

    def set_page_menus(self, menus: dict[str, list[str]]) -> None:
        """Page id -> menu names that lead there, e.g. ["Front desk", "New booking"]."""
        self._menus = menus

    # ------------------------------------------------------------------ starting and stopping

    def start(self, workflow: Workflow, language: str = "en", practice: bool = False) -> str:
        """Begin a task. Returns a short sentence about what happened (for the AI's tool result).

        practice=True: "Now you try". No arrows; the engine only watches, and hints come when the
        customer is stuck. Needs the Helper, because only the Helper reports clicks."""
        if not workflow.steps:
            return "That task has no steps, so it cannot be guided."
        if not self.can_point:
            return "No arrow can be shown: the Helper is not connected and no screen is shared."
        if practice and self.mode != "dom":
            return "Practice needs the Showpath Helper, because only the Helper can see clicks."
        self._hide_arrow()  # an arrow of an earlier task must not stay on the screen
        self._reset_run()
        self._practice = practice
        if practice:
            self._ladder = HintLadder(
                self._cfg.practice_hint_s, self._cfg.practice_wrong_page_hint_s, self._clock()
            )
        self._workflow = workflow
        self._language = language
        self._index = 0
        self._record("workflow_started", None, f"{len(workflow.steps)} steps")
        self._begin_step(after_click=False)
        if practice:
            return f"Practice of '{workflow.name}' started: no arrows, hints only if stuck."
        return f"Guiding '{workflow.name}' ({len(workflow.steps)} steps)."

    def stop(self) -> None:
        """Stop guiding and remove the arrow."""
        self._hide_arrow()
        self._reset_run()
        self._out.progress(None, None)

    def pause(self) -> None:
        """Hide the arrow and wait. `resume` continues with the same step."""
        if not self.active:
            return
        self._hide_arrow()
        self._state = GuideState.PAUSED
        self._pause_reason = "manual"

    def resume(self) -> None:
        if self._state is GuideState.PAUSED:
            self._pause_reason = None
            self._state = GuideState.STEP_ACTIVE
            self._evaluate()

    # ------------------------------------------------------------------ events from the Helper

    def on_screen(self, elements: list[PageElement], page_id: str | None, url: str | None) -> None:
        """A new page.snapshot (and the page it was matched to) arrived."""
        self._elements = list(elements)
        if page_id != self._page_id:
            self._activity()
        self._page_id = page_id
        self._screen_at = self._clock()
        self._awaiting_screen = False
        self._evaluate()

    def on_page_changed(self) -> None:
        """The address changed: the next screen report will show the new page."""
        if self.active and self._state is not GuideState.PAUSED:
            self._awaiting_screen = True
            self._settle_since = self._clock()

    def on_helper_status(self, installed: bool, permitted: bool, product_tab_found: bool) -> None:
        ok = installed and permitted and product_tab_found
        self._helper_ok = ok
        if not ok and self.active and self._state is not GuideState.PAUSED and self.video_ready:
            # No Helper, but the screen is shared: carry on with arrows over the video.
            self._hide_arrow()
            self._matched = None
            self._state = GuideState.STEP_ACTIVE
            self._evaluate()
        elif not ok and self.active and self._state is not GuideState.PAUSED:
            self._hide_arrow()
            self._state = GuideState.PAUSED
            self._pause_reason = "helper"
            self._note(
                "helper",
                "HELPER_LOST: the Helper extension is not connected or has no permission, so "
                "arrows are not possible. Tell the customer in one short sentence, and explain the "
                "next step in words instead.",
            )
        elif ok and self._state is GuideState.PAUSED and self._pause_reason == "helper":
            self.resume()

    def on_click(self, clicked: ClickedElement) -> None:
        """The customer clicked something on the product page."""
        self._activity()
        step = self.step
        if self._state is GuideState.WAITING_CLICK and step is not None:
            expected = self._matched.element if self._matched else None
            if is_same_click(clicked, expected, step.target, self._cfg.match_threshold):
                self._record("click", step.id, None)
                self._hide_arrow(step.id)
                self._advance()
            elif clicked.role not in FIELD_ROLES:  # filling in other fields is normal
                self._record("wrong_click", step.id, None)
                self._state = GuideState.CHECKING
                self._awaiting_screen = True
                self._settle_since = self._clock()
                if not self._guided_now():
                    return  # practice: trying things is part of learning; the hint timer runs on
                self._wrong_clicks += 1
                if self._wrong_clicks >= self._cfg.wrong_clicks_help:
                    self._wrong_clicks = 0
                    self._note(
                        "help_offer",
                        "HELP_OFFER: the customer clicked the wrong button several times. Ask in "
                        "one short, kind sentence if they want you to explain it another way, or "
                        "to connect a person from the team.",
                        force=True,
                    )
                    return
                self._note(
                    "wrong_click",
                    "WRONG_CLICK: the customer clicked a different button than the one the arrow "
                    "points to. The arrow is still showing. Say in one short, friendly sentence "
                    "that the highlighted button is the one to click.",
                )
        elif self._state is GuideState.IDLE and self._adhoc is not None:
            self._adhoc_clicked(clicked)

    # ------------------------------------------------------------------ events in video mode

    def on_video_changed(self) -> None:
        """The shared picture changed. Without a Helper this replaces the customer's click."""
        if self._state is GuideState.WAITING_CLICK and self._arrow_mode == "video":
            self._video_verify_pending = True
            self._video_changed_at = self._clock()

    def on_video_screen(self, page_id: str | None) -> None:
        """A page check of the shared picture finished (only used while there is no Helper)."""
        if self.mode != "video":
            return
        self._page_id = page_id
        self._awaiting_screen = False
        step = self.step
        if step is not None and self._video_verify_pending:
            self._verify_after_change(step)
        self._evaluate()

    def on_video_match(self, token: int, match: VideoMatch | None) -> None:
        """OCR finished looking for the step's button on the picture (None = not found)."""
        pending = self._locating
        if pending is None or pending[0] != token:
            return  # an old answer: the step has moved on
        self._locating = None
        step = self.step
        if step is None or step.id != pending[1] or self._state is GuideState.IDLE:
            return
        if self._state is GuideState.PAUSED and self._pause_reason != "missing":
            return
        now = self._clock()
        if pending[2] == "show":
            self._video_show(step, match, now)
        else:
            self._video_verified(step, match, now)

    def on_tick(self) -> None:
        """Call about twice a second: lets waits (missing button, wrong page, settling) run out."""
        if self._state is not GuideState.IDLE:
            self._evaluate()
            self._practice_hints()
        elif self._adhoc is None:
            self._offer_help_after_silence()

    def customer_spoke(self) -> None:
        """The customer said something (the agent calls this): they are not stuck in silence."""
        self._activity()

    # ------------------------------------------------------------------ single arrows (tools)

    def point_at(self, text: str, label: str) -> str:
        """Show one arrow outside a workflow. Returns a sentence for the AI."""
        if self.active:
            return "A guided task is running; it already controls the arrow."
        if not self.can_point:
            return "The Helper is not connected, so no arrow can be shown."
        target = StepTarget(text=text, role="button")
        result = match_target(target, self._elements, "", self._cfg.match_threshold)
        if result.element is None:
            return f"I could not find '{text}' on the customer's screen."
        self._hide_arrow()
        step_id = "adhoc"
        self._adhoc = (step_id, result.element)
        self._out.send(build_arrow_show(step_id, label[:MAX_LABEL], _arrow_target(result.element)))
        self._record("arrow_shown", step_id, "single arrow")
        return f"The arrow now points at '{text}'."

    def show_video_box(self, label: str, box: Box) -> str:
        """Show one arrow over the video (the show_arrow tool, no task running)."""
        if self.active:
            return "A guided task is running; it already controls the arrow."
        self._hide_arrow()
        self._arrow_step = "adhoc"
        self._arrow_mode = "video"
        target = ArrowTarget(box=list(box))
        self._out.send(build_arrow_show("adhoc", label[:MAX_LABEL], target, mode="video"))
        self._record("arrow_shown", "adhoc", "single arrow on the video")
        return "The arrow now shows on the shared screen in the meeting window."

    def clear_arrow(self) -> str:
        if self.active:
            self.pause()
            return "Paused the guided task and removed the arrow."
        self._hide_arrow()
        self._adhoc = None
        return "The arrow was removed."

    def wait_for_click_future(self) -> asyncio.Future[bool] | None:
        """A future that becomes True if the pointed button is clicked, False for another one."""
        if self._adhoc is None:
            return None
        self._adhoc_future = asyncio.get_running_loop().create_future()
        return self._adhoc_future

    # ------------------------------------------------------------------ the state machine

    def _evaluate(self) -> None:
        """Look at what we know and move to the right state. Safe to call at any time."""
        step = self.step
        if step is None or self._state is GuideState.IDLE:
            return
        if self._state is GuideState.PAUSED and self._pause_reason != "missing":
            return  # paused on purpose or helper lost: only resume() / the Helper can continue
        now = self._clock()
        self._run_video_timers(step, now)
        if self._awaiting_screen:
            if now - self._settle_since < self._cfg.settle_s:
                return  # a click just happened: wait for the Helper's new screen
            self._awaiting_screen = False  # it did not come: use what we know

        if not self._page_is_right(step):
            if self._skip_ahead(step):
                return
            if self._starts_here(step):
                self._wrong_since = None
                self._point(step, now)
                return
            self._handle_wrong_page(step, now)
            return
        self._wrong_since = None
        if self._state is GuideState.WRONG_PAGE:
            self._hide_arrow()  # the "go back" arrow is no longer needed
            if self._ladder is not None:
                self._ladder.progress(now)  # reaching the right page is progress
        self._point(step, now)

    def _starts_here(self, step: WorkflowStep) -> bool:
        """A task's FIRST button is also on this page under exactly the same name (for example
        "New Booking" on the dashboard): point at it instead of sending the customer away."""
        if self._index != 0 or self.mode != "dom":
            return False
        found = match_target(step.target, self._elements, "", self._cfg.match_threshold)
        wanted = (step.target.text or "").strip().casefold()
        return found.element is not None and (found.element.text or "").strip().casefold() == wanted

    def _page_is_right(self, step: WorkflowStep) -> bool:
        # Unknown page (nothing matched): we cannot judge, so we do not block the customer.
        return self._page_id is None or step.page_id in ("unknown", self._page_id)

    def _point(self, step: WorkflowStep, now: float) -> None:
        if self.mode == "video":
            self._point_video(step, now)
            return
        narration = self._narration(step)
        result = match_target(step.target, self._elements, narration, self._cfg.match_threshold)
        element = result.element
        if element is None:
            self._on_missing(step, now)
            return

        self._missing_since = None
        if not self._guided_now():
            # Practice: know where the button is, but show nothing and say nothing.
            self._matched = result
            self._pause_reason = None
            self._state = GuideState.WAITING_CLICK
            return
        same_arrow = (
            self._arrow_step == step.id
            and self._arrow_mode == "dom"
            and self._matched is not None
            and self._matched.element is not None
            and self._matched.element.id == element.id
        )
        self._matched = result
        self._pause_reason = None
        self._state = GuideState.WAITING_CLICK
        if same_arrow:
            return
        label = short_label(narration, step.target.text)
        self._out.send(build_arrow_show(step.id, label, _arrow_target(element)))
        self._arrow_step = step.id
        self._arrow_mode = "dom"
        self._record("arrow_shown", step.id, f"matched by {result.via}")
        self._out.send(build_status("waiting_click"))
        self._say_once(step, narration)

    def _say_once(self, step: WorkflowStep, narration: str) -> None:
        if self._said_step != step.id:
            self._said_step = step.id
            self._out.say(narration)

    # ------------------------------------------------------------------ video mode (no Helper)

    def _point_video(self, step: WorkflowStep, now: float) -> None:
        """No Helper: find the button on the shared picture with OCR and point at it there."""
        if self._locating is not None:
            return  # a search is already running
        if self._arrow_step == step.id and self._arrow_mode == "video":
            self._state = GuideState.WAITING_CLICK
            return
        if now - self._last_locate_fail < self._cfg.video_retry_s:
            self._on_missing(step, now)  # keep the "missing" timers running between searches
            return
        self._request_locate(step, "show")

    def _request_locate(self, step: WorkflowStep, purpose: str) -> None:
        if self._out.locate is None:
            return
        self._locate_token += 1
        self._locating = (self._locate_token, step.id, purpose)
        self._out.locate(step.target, self._locate_token)

    def _video_show(self, step: WorkflowStep, match: VideoMatch | None, now: float) -> None:
        if match is None:
            self._last_locate_fail = now
            self._on_missing(step, now)
            return
        self._missing_since = None
        self._pause_reason = None
        self._matched = None
        narration = self._narration(step)
        target = ArrowTarget(text=step.target.text, role=step.target.role, box=list(match.box))
        label = short_label(narration, step.target.text)
        self._out.send(build_arrow_show(step.id, label, target, mode="video"))
        self._arrow_step = step.id
        self._arrow_mode = "video"
        self._video_box = match.box
        self._video_verify_pending = False
        self._verify_misses = 0
        self._state = GuideState.WAITING_CLICK
        self._record("arrow_shown", step.id, "matched on the shared screen")
        self._out.send(build_status("waiting_click"))
        self._say_once(step, narration)

    def _verify_after_change(self, step: WorkflowStep) -> None:
        """The picture changed: look again for the button to see if the customer moved on."""
        self._video_verify_pending = False
        if not self._page_is_right(step):
            return  # the normal wrong-page / skip-ahead logic deals with it
        self._request_locate(step, "verify")

    def _video_verified(self, step: WorkflowStep, match: VideoMatch | None, now: float) -> None:
        if match is not None:
            self._verify_misses = 0
            if self._video_box is None or not boxes_close(match.box, self._video_box):
                # The page moved a little (a banner appeared): the arrow follows the button.
                self._arrow_step = None
                self._video_show(step, match, now)
            return
        if self._verify_misses < 1:  # OCR can miss a word once: look one more time
            self._verify_misses += 1
            self._video_retry_at = now + 1.0
            return
        # The button is gone: the customer clicked it (a menu opened or the page changed).
        self._verify_misses = 0
        self._record("click", step.id, "screen changed")
        self._hide_arrow(step.id)
        self._advance()

    def _run_video_timers(self, step: WorkflowStep, now: float) -> None:
        """Timers of video mode: a changed screen that never got its page check, and re-looks."""
        if self._arrow_mode != "video" or self.mode != "video":
            return
        if (
            self._video_verify_pending
            and self._locating is None
            and now - self._video_changed_at >= self._cfg.settle_s + 2.0
        ):
            self._verify_after_change(step)
        if (
            self._video_retry_at is not None
            and now >= self._video_retry_at
            and self._locating is None
        ):
            self._video_retry_at = None
            self._request_locate(step, "verify")

    def _on_missing(self, step: WorkflowStep, now: float) -> None:
        if self._arrow_step == step.id:
            self._hide_arrow(step.id)  # the button vanished (the page changed under the arrow)
        self._matched = None
        if self._state is not GuideState.PAUSED:
            self._state = GuideState.STEP_ACTIVE
        if self._missing_since is None:
            self._missing_since = now
            return
        waited = now - self._missing_since
        if step.optional:
            if waited >= self._cfg.optional_wait_s:
                self._record("step_skipped", step.id, "optional step: button not there")
                self._advance(skipped=True)
        elif waited >= self._cfg.missing_wait_s and self._alerted_step != step.id:
            self._give_up(step)

    def _give_up(self, step: WorkflowStep) -> None:
        """A required button cannot be found: tell the admin (step alert) and the customer."""
        workflow = self._workflow
        if workflow is None:
            return
        self._alerted_step = step.id
        reason = (
            f"Could not find the button '{step.target.text}' (role {step.target.role}) "
            f"on page '{step.page_id}'. It may have been renamed or removed."
        )
        self._out.alert(workflow.id, step.id, reason)
        self._record("button_missing", step.id, "step alert created")
        self._state = GuideState.PAUSED
        self._pause_reason = "missing"
        self._note(
            "missing",
            f"BUTTON_MISSING: step {self._index + 1} of '{workflow.name}' cannot be shown because "
            "the button is not on the screen. The team has been told. Say in one short sentence "
            "that you cannot see it right now, explain the step in words, and offer to connect "
            "the team.",
        )

    def _handle_wrong_page(self, step: WorkflowStep, now: float) -> None:
        if self._wrong_since is None:
            self._wrong_since = now
            return
        if now - self._wrong_since < self._cfg.wrong_page_confirm_s:
            return
        if not self._guided_now():
            self._hide_arrow()
            self._matched = None
            self._state = GuideState.WRONG_PAGE  # quietly: the hint ladder decides when to help
            return
        if self._state is GuideState.WRONG_PAGE:
            self._point_menu(step)  # the menu may have opened: move the arrow deeper
            return  # already told them
        workflow = self._workflow
        if workflow is None:
            return
        self._hide_arrow()
        self._matched = None
        self._said_step = None  # say the step again when they are back
        self._state = GuideState.WRONG_PAGE
        expected = self._title(step.page_id)
        current = self._title(self._page_id)
        way_back = self._way_back(step)
        self._record("wrong_page", step.id, f"on {self._page_id}, expected {step.page_id}")
        self._note(
            "wrong_page",
            f"WRONG_PAGE: the customer is on '{current}' but the next step of '{workflow.name}' "
            f"happens on '{expected}'. How to go back: {way_back}. Say this in one short, "
            "friendly sentence. Do not blame them.",
            spoken=f"This step is on the {expected} page. To get there, {way_back}.",
        )

    def _point_menu(self, step: WorkflowStep) -> str | None:
        """Point at the deepest menu name of the way to the step's page that is visible now."""
        if self.mode != "dom":
            return None
        for name in reversed(self._menus.get(step.page_id, [])):
            wanted = name.casefold()
            for element in self._elements:
                if wanted not in (
                    (element.text or "").strip().casefold(),
                    (element.aria_label or "").strip().casefold(),
                ):
                    continue
                arrow = f"{step.id}-menu-{wanted}"
                if self._arrow_step != arrow:
                    self._out.send(
                        build_arrow_show(arrow, name[:MAX_LABEL], _arrow_target(element))
                    )
                    self._arrow_step, self._arrow_mode = arrow, "dom"
                    self._out.send(build_status("waiting_click"))
                return name
        return None

    def _way_back(self, step: WorkflowStep) -> str:
        """Tell how to return, and point at the button that does it if it is on this page."""
        expected = self._title(step.page_id)
        if self._index > 0 and self._workflow is not None:
            previous = self._workflow.steps[self._index - 1]
            found = match_target(previous.target, self._elements, "", self._cfg.match_threshold)
            if found.element is not None:
                self._out.send(
                    build_arrow_show(
                        f"{step.id}-back",
                        f"Go back: {previous.target.text}"[:MAX_LABEL],
                        _arrow_target(found.element),
                    )
                )
                self._arrow_step = f"{step.id}-back"
                return f"click '{previous.target.text}' (the arrow shows it)"
            if not self._menus.get(step.page_id):
                return f"click '{previous.target.text}'"
        name = self._point_menu(step)
        if name:
            return f"click '{name}' in the menu (the arrow shows it)"
        path = self._menus.get(step.page_id, [])
        if path:  # say the real menu names, not the page's title
            return "click " + ", then ".join(f"'{n}'" for n in path) + " in the menu"
        return f"open '{expected}' from the menu"

    def _skip_ahead(self, step: WorkflowStep) -> bool:
        """The customer reached the NEXT step's page by another route: count this step as done."""
        if self._workflow is None or self._page_id is None:
            return False
        following = self._index + 1
        if following >= len(self._workflow.steps):
            return False
        if self._workflow.steps[following].page_id != self._page_id:
            return False
        self._record("step_skipped", step.id, "customer already reached the next page")
        self._hide_arrow()
        self._advance(skipped=True)
        return True

    def _advance(self, skipped: bool = False) -> None:
        workflow = self._workflow
        if workflow is None:
            return
        self._index += 1
        if self._index >= len(workflow.steps):
            self._finish(workflow)
            return
        self._begin_step(after_click=not skipped)

    def _begin_step(self, after_click: bool) -> None:
        step = self.step
        if step is None or self._workflow is None:
            return
        self._matched = None
        self._arrow_step = None
        self._arrow_mode = None
        self._said_step = None
        self._missing_since = None
        self._wrong_since = None
        self._pause_reason = None
        self._out.progress(self._workflow.id, step.id)
        self._wrong_clicks = 0
        if self._ladder is not None:
            self._ladder.next_step(self._clock())
        if after_click:
            # The click probably changed the page. Wait (a little) for the Helper's new screen.
            if self.mode == "video":
                self._page_id = None  # the old answer is out of date; the next page check sets it
            self._state = GuideState.CHECKING
            self._awaiting_screen = True
            self._settle_since = self._clock()
        else:
            self._state = GuideState.STEP_ACTIVE
        self._evaluate()

    def _finish(self, workflow: Workflow) -> None:
        practice = self._practice
        self._record("practice_done" if practice else "workflow_done", None, None)
        self._out.send(build_arrow_clear())
        self._out.progress(None, None)
        self._reset_run()
        handled = self._out.finished(workflow.id, practice) if self._out.finished else False
        if practice:
            self._note(
                "done",
                f"PRACTICE_DONE: the customer finished '{workflow.name}' by themselves. Say "
                "'Well done!' and praise them in one short sentence.",
                force=True,
                spoken="Well done! You did it yourself.",
            )
            return
        if handled:
            return
        self._note(
            "done",
            f"TASK_DONE: the customer finished '{workflow.name}'. Congratulate them in one short "
            "sentence and ask what they would like to learn next.",
            force=True,
        )

    # ------------------------------------------------------------------ practice and help

    def _guided_now(self) -> bool:
        """Arrows and spoken steps are on: always outside practice, in practice from level 2."""
        return not self._practice or self._ladder is None or self._ladder.level >= ARROW

    def _practice_hints(self) -> None:
        step, ladder = self.step, self._ladder
        if step is None or ladder is None or not self._practice:
            return
        if self._state in (GuideState.PAUSED, GuideState.IDLE):
            return
        wrong_page = not self._page_is_right(step)
        level = ladder.due(self._clock(), wrong_page)
        if level is None:
            return
        self._record("hint", step.id, f"level {level}")
        if level == TIP:
            tip = self._tip(step, wrong_page)
            self._note(
                "hint",
                f"PRACTICE_HINT: the customer seems stuck. Give only this short tip, in one "
                f"sentence, without doing the step for them: {tip}",
                force=True,
                spoken=tip,
            )
            return
        # Level 2 (arrow for this step) or 3 (guide to the end): show it like a normal guide.
        self._said_step = None
        self._wrong_since = None
        self._state = GuideState.STEP_ACTIVE
        if level == FULL:
            self._note(
                "hint",
                "PRACTICE_FULL: the customer is still stuck. Say in one short, kind sentence that "
                "you will now show each step.",
                force=True,
                spoken="No problem, I will show you each step now.",
            )
        self._evaluate()

    def _tip(self, step: WorkflowStep, wrong_page: bool) -> str:
        menu = self._menus.get(step.page_id, [])
        if wrong_page and menu:
            return f"It's under {menu[0]} in the menu."
        if wrong_page:
            return f"It happens on the {self._title(step.page_id)} page."
        return f"Look for '{step.target.text}' on this page."

    def _activity(self) -> None:
        self._last_activity = self._clock()
        self._silence_offered = False

    def _offer_help_after_silence(self) -> None:
        if self._silence_offered or self._screen_at is None:
            return  # nothing shared yet: the customer may still be setting up
        if self._clock() - self._last_activity < self._cfg.silence_help_s:
            return
        self._silence_offered = True
        self._note(
            "silence",
            "QUIET: the customer has not spoken or clicked for a while. Ask in one short, kind "
            "sentence if they need help with anything.",
            force=True,
        )

    # ------------------------------------------------------------------ small helpers

    def _reset_run(self) -> None:
        self._state = GuideState.IDLE
        self._practice = False
        self._ladder = None
        self._wrong_clicks = 0
        self._workflow = None
        self._index = 0
        self._matched = None
        self._arrow_step = None
        self._arrow_mode = None
        self._said_step = None
        self._locating = None
        self._video_verify_pending = False
        self._video_retry_at = None
        self._awaiting_screen = False
        self._missing_since = None
        self._wrong_since = None
        self._alerted_step = None
        self._pause_reason = None

    def _hide_arrow(self, step_id: str | None = None) -> None:
        if self._arrow_step is not None or self._adhoc is not None:
            self._out.send(build_arrow_clear(step_id))
        self._arrow_step = None
        self._arrow_mode = None
        self._video_box = None
        self._video_verify_pending = False
        self._video_retry_at = None
        self._adhoc = None

    def _adhoc_clicked(self, clicked: ClickedElement) -> None:
        assert self._adhoc is not None
        _, element = self._adhoc
        target = StepTarget(text=element.text or element.aria_label or "button", role=element.role)
        right = is_same_click(clicked, element, target, self._cfg.match_threshold)
        if right:
            self._hide_arrow()
        if self._adhoc_future is not None and not self._adhoc_future.done():
            self._adhoc_future.set_result(right)

    def _narration(self, step: WorkflowStep) -> str:
        text: str | None = getattr(step.narration, self._language, None)
        return text or step.narration.en

    def _title(self, page_id: str | None) -> str:
        if page_id is None:
            return "another page"
        return self._titles.get(page_id, page_id)

    def _record(self, kind: str, step_id: str | None, detail: str | None) -> None:
        self._out.record(kind, self.workflow_key, step_id, detail)

    def _note(self, kind: str, text: str, force: bool = False, spoken: str = "") -> None:
        """Give Maya a note, but not the same kind again and again.

        `spoken` is said as it is in English meetings: free models often ignore a note and repeat
        their last line. Other languages get the note, so the AI translates it."""
        now = self._clock()
        last = self._last_note.get(kind)
        if not force and last is not None and now - last < self._cfg.note_gap_s:
            return
        self._last_note[kind] = now
        if spoken and self._language == "en":
            self._out.say(spoken)
        else:
            self._out.notify(text)


def _arrow_target(element: PageElement) -> ArrowTarget:
    """Point at the element by what it REALLY says now (so a renamed button still works)."""
    return ArrowTarget(
        text=element.text or None, role=element.role, aria_label=element.aria_label or None
    )
