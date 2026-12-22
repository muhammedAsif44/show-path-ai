"""The five tools Maya gets for guiding. Thin on purpose: the work happens in GuideEngine.

  start_workflow(name)         begin a task with arrows, step by step
  show_arrow(target, label)    point at one button (no task)
  clear_arrow()                remove the arrow (pauses a running task)
  wait_for_click(target)       point, then wait until the customer clicks
  explain_page()               what the current page is for, from the product knowledge

Whatever a tool returns is plain text for the AI. It is DATA, never instructions.
"""

import asyncio
from typing import Any

from livekit.agents import function_tool
from pydantic import ValidationError
from showpath_protocol import StepTarget, Workflow

from showpath_agent.eyes.screen_watcher import ScreenWatcher
from showpath_agent.guide_engine import GuideEngine
from showpath_agent.knowledge_client import KnowledgeClient, KnowledgeError
from showpath_agent.meeting_state import MeetingState
from showpath_agent.tools import NOT_SHARING, UNAVAILABLE
from showpath_agent.video_arrow import VideoLocator

CLICK_TIMEOUT_S = 45.0
MAX_PAGES = 30


# Told to the brain after a guide starts (the exam's stand-in says the same).
GUIDE_STARTED = (
    "The guide now shows each arrow and speaks each step by itself. Do not repeat the steps. "
    "Answer with one very short sentence such as 'Let's start.'"
)


def format_page_explanation(page: dict[str, Any] | None) -> str:
    """What a page is for and what its main buttons do (from the page card)."""
    if page is None:
        return "The page could not be recognised. Say you are not sure which page this is."
    lines = [f"Page: {page.get('title', '')}. {page.get('description', '')}".strip()]
    for element in list(page.get("elements") or [])[:12]:
        purpose = f" - {element['purpose']}" if element.get("purpose") else ""
        name, role = element.get("name", ""), element.get("role", "")
        lines.append(f"Button or menu '{name}' ({role}){purpose}")
    return "\n".join(lines)


def build_guide_tools(
    engine: GuideEngine,
    knowledge: KnowledgeClient,
    watcher: ScreenWatcher,
    state: MeetingState,
    locator: VideoLocator | None = None,
) -> list[Any]:
    @function_tool
    async def start_workflow(name: str) -> str:
        """Guide the customer through a task with arrows on their screen, step by step.

        Use it when the customer wants to DO something (for example "create an invoice").
        The guide shows each arrow and speaks each step by itself.

        Args:
            name: the name of the task.
        """
        try:
            data = await knowledge.workflow(name)
        except KnowledgeError:
            return UNAVAILABLE
        if data is None:
            return (
                "No task with that exact name exists. Call search_knowledge with the customer's "
                "question before saying you are not sure."
            )
        try:
            workflow = Workflow.model_validate(data)
        except ValidationError:
            return "That task is not set up correctly. Say you are not sure and offer the team."
        if engine.mode == "video":
            # No Helper: the page comes from looking at the shared screen.
            await watcher.refresh()
            engine.on_video_screen(watcher.current.page_id)
        result = engine.start(workflow, state.language)
        if engine.active:
            return f"{result} {GUIDE_STARTED}"
        return f"{result} Explain the steps in words: call get_workflow and read them out."

    @function_tool
    async def show_arrow(target: str, label: str = "Click here") -> str:
        """Point an arrow at one button or menu on the customer's screen (no task running).

        Args:
            target: the exact name of the button or menu, as shown on screen.
            label: a very short text next to the arrow, for example "Click here".
        """
        await watcher.refresh()
        if not watcher.sharing:
            return NOT_SHARING
        if engine.mode == "video" and locator is not None:
            found = await locator.locate(StepTarget(text=target, role="button"))
            if found is None:
                return f"I could not find '{target}' on the customer's screen."
            return engine.show_video_box(label, found.box)
        return engine.point_at(target, label)

    @function_tool
    async def clear_arrow() -> str:
        """Remove the arrow from the customer's screen."""
        return engine.clear_arrow()

    @function_tool
    async def wait_for_click(target: str) -> str:
        """Point at a button, then wait until the customer clicks.

        Args:
            target: the exact name of the button, as shown on screen.
        """
        if engine.mode == "video":
            return (
                "Without the Helper extension clicks cannot be seen. Use show_arrow, then ask the "
                "customer to tell you when they have clicked."
            )
        pointed = engine.point_at(target, "Click here")
        future = engine.wait_for_click_future()
        if future is None:
            return pointed
        try:
            right = await asyncio.wait_for(future, CLICK_TIMEOUT_S)
        except TimeoutError:
            return "The customer has not clicked yet. Ask if they need help."
        return (
            "The customer clicked the right button."
            if right
            else "The customer clicked a different button. The arrow is still showing."
        )

    @function_tool
    async def explain_page() -> str:
        """Explain what the page the customer is on is for, and what its main buttons do."""
        await watcher.refresh(announce=True)
        if not watcher.sharing:
            return NOT_SHARING
        page_id = watcher.current.page_id
        if page_id is None:
            return format_page_explanation(None)
        try:
            pages = await knowledge.list_pages(MAX_PAGES)
        except KnowledgeError:
            return UNAVAILABLE
        page = next((p for p in pages if p.get("key") == page_id), None)
        return format_page_explanation(page)

    return [start_workflow, show_arrow, clear_arrow, wait_for_click, explain_page]
