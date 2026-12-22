"""The tools Maya has during a test: the real knowledge tools, and stand-ins for the arrow tools.

The prompt tells her to use start_workflow and the arrow tools. A test has no screen, so these
answer in words. Without them the AI service rejects the call and the question fails unfairly.
"""

from typing import Any

from livekit.agents import function_tool

from showpath_agent.eyes.screen_watcher import ScreenWatcher
from showpath_agent.guide_tools import GUIDE_STARTED
from showpath_agent.knowledge_client import KnowledgeClient, KnowledgeError
from showpath_agent.tools import build_tools, format_workflow

NO_ARROW = "Arrows are not possible right now. Explain in words."


def build_exam_tools(watcher: ScreenWatcher, knowledge: KnowledgeClient) -> list[Any]:
    @function_tool
    async def start_workflow(name: str) -> str:
        """Guide the customer through a task with arrows on their screen, step by step.

        Use it when the customer wants to DO something (for example "create an invoice").

        Args:
            name: the name of the task.
        """
        try:
            workflow = await knowledge.workflow(name)
        except KnowledgeError:
            return NO_ARROW
        # Same words as the real tool after a guide starts, so the judge sees what Maya was told.
        text = format_workflow(workflow)
        return f"{text}\n{GUIDE_STARTED}" if workflow is not None else text

    @function_tool
    async def show_arrow(target: str, label: str = "Click here") -> str:
        """Point an arrow at one button or menu on the customer's screen.

        Args:
            target: the exact name of the button or menu.
            label: a very short text next to the arrow.
        """
        return NO_ARROW

    @function_tool
    async def clear_arrow() -> str:
        """Remove the arrow from the customer's screen."""
        return NO_ARROW

    @function_tool
    async def wait_for_click(target: str) -> str:
        """Point at a button, then wait until the customer clicks.

        Args:
            target: the exact name of the button.
        """
        return NO_ARROW

    @function_tool
    async def explain_page() -> str:
        """Explain what the page the customer is on is for, and what its main buttons do."""
        return "The customer is not sharing their screen."

    return [
        *build_tools(watcher, knowledge),
        start_workflow,
        show_arrow,
        clear_arrow,
        wait_for_click,
        explain_page,
    ]
