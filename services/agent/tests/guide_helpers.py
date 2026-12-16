"""Shared fakes for the GuideEngine tests: a fake clock, an output recorder and sample data."""

from dataclasses import dataclass, field
from typing import Any

from showpath_protocol import AnyMessage, ClickedElement, PageElement, StepTarget, Workflow

from showpath_agent.guide_engine import GuideConfig, GuideEngine, GuideOutputs

TITLES = {
    "dashboard": "Dashboard",
    "invoices-list": "Invoices",
    "invoice-edit": "New invoice",
    "reports": "Reports",
}


def step(
    step_id: str, page: str, text: str, narration: str, role: str = "button", optional: bool = False
) -> dict[str, Any]:
    return {
        "id": step_id,
        "page_id": page,
        "target": {"text": text, "role": role},
        "narration": {"en": narration},
        "optional": optional,
    }


def workflow() -> Workflow:
    return Workflow.model_validate(
        {
            "id": "create-invoice",
            "name": "Create invoice",
            "description": "Make one invoice",
            "example_questions": ["How do I create an invoice?"],
            "steps": [
                step("s1", "dashboard", "Sales", "Click Sales on the left.", role="link"),
                step("s2", "invoices-list", "New Invoice", "Click New Invoice to start."),
                step(
                    "s3", "invoice-edit", "Skip tour", "Close the tour if it shows.", optional=True
                ),
                step("s4", "invoice-edit", "Save Invoice", "Press Save Invoice when you are done."),
            ],
        }
    )


def el(element_id: str, text: str, role: str = "button", aria: str | None = None) -> PageElement:
    data: dict[str, Any] = {
        "id": element_id,
        "text": text,
        "role": role,
        "box": [0.1, 0.1, 0.1, 0.05],
    }
    if aria:
        data["aria_label"] = aria
    return PageElement.model_validate(data)


def clicked(element: PageElement) -> ClickedElement:
    return ClickedElement(id=element.id, text=element.text, role=element.role)


DASHBOARD = [
    el("e-dash", "Dashboard", "link"),
    el("e-sales", "Sales", "link"),
    el("e-rep", "Reports", "link"),
]
INVOICES = [
    el("e-new", "New Invoice"),
    el("e-sales2", "Sales", "link"),
    el("e-rep2", "Reports", "link"),
]
EDIT = [el("e-save", "Save Invoice"), el("e-cancel", "Cancel")]
EDIT_WITH_TOUR = [el("e-skip", "Skip tour"), *EDIT]
REPORTS = [el("e-sales3", "Sales", "link"), el("e-export", "Export")]


class Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


@dataclass
class Recorder:
    sent: list[AnyMessage] = field(default_factory=list)
    said: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    records: list[tuple[str, str | None, str | None, str | None]] = field(default_factory=list)
    alerts: list[tuple[str, str, str]] = field(default_factory=list)
    progress: list[tuple[str | None, str | None]] = field(default_factory=list)
    located: list[tuple[StepTarget, int]] = field(default_factory=list)
    video: bool = False  # is a screen shared (video mode available)?

    def outputs(self) -> GuideOutputs:
        return GuideOutputs(
            send=self.sent.append,
            say=self.said.append,
            notify=self.notes.append,
            record=lambda *args: self.records.append(args),
            alert=lambda *args: self.alerts.append(args),
            progress=lambda *args: self.progress.append(args),
            locate=lambda target, token: self.located.append((target, token)),
            video_ready=lambda: self.video,
        )

    def types(self) -> list[str]:
        return [m.type for m in self.sent]

    def kinds(self) -> list[str]:
        return [r[0] for r in self.records]

    def arrows(self) -> list[Any]:
        return [m for m in self.sent if m.type == "arrow.show"]


class Rig:
    """An engine with a fake clock and a recorder. `wait()` moves time and runs the timers."""

    def __init__(self) -> None:
        self.clock = Clock()
        self.rec = Recorder()
        self.engine = GuideEngine(self.rec.outputs(), GuideConfig(), self.clock, dict(TITLES))

    def screen(
        self, elements: list[PageElement], page: str | None, url: str = "https://x/"
    ) -> None:
        self.engine.on_screen(elements, page, url)

    def wait(self, seconds: float) -> None:
        # In small steps, like the real half-second timer.
        remaining = seconds
        while remaining > 0:
            self.clock.now += min(0.5, remaining)
            remaining -= 0.5
            self.engine.on_tick()
