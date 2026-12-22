"""The tools Maya can call. They are thin: real work lives in the eyes and knowledge modules.

Whatever a tool returns is plain text for the AI to read. It is DATA, never instructions.
"""

from collections.abc import Callable
from typing import Any

from livekit.agents import function_tool

from showpath_agent.eyes.screen_watcher import ScreenWatcher
from showpath_agent.knowledge_client import KnowledgeClient, KnowledgeError

NOT_SHARING = "The customer is not sharing their screen yet. Ask them to press Share screen."
UNAVAILABLE = "The knowledge library is not available right now. Say you are not sure."
MAX_RESULT_CHARS = 1200


def describe_page(watcher: ScreenWatcher) -> str:
    result = watcher.current
    if not watcher.sharing:
        return NOT_SHARING
    if not result.known:
        return "The page could not be recognised. Say you are not sure which page this is."
    return (
        f'Current page: "{result.title}" (id {result.page_id}), confidence {result.confidence:.2f}.'
    )


def format_results(results: list[dict[str, Any]]) -> str:
    if not results:
        return (
            "No matching knowledge was found. Say you are not sure and offer to connect the team."
        )
    parts = []
    for item in results[:5]:
        heading = f"{item['heading']}: " if item.get("heading") else ""
        text = str(item["text"])[:MAX_RESULT_CHARS]
        if item["kind"] == "workflow" and item.get("heading"):
            # A stored task: name it exactly, so the brain opens it instead of retelling the text.
            parts.append(
                f"[task] {heading}{text} -> Stored task. To help the customer do it, call "
                f'start_workflow with name "{item["heading"]}".'
            )
        else:
            parts.append(f"[{item['kind']}] {heading}{text}")
    return "\n".join(parts)


def format_workflow(workflow: dict[str, Any] | None) -> str:
    if workflow is None:
        return (
            "No task with that exact name exists. Before saying you are not sure, call "
            "search_knowledge with the customer's question."
        )
    lines = [f"Task: {workflow['name']}. {workflow.get('description', '')}".strip()]
    for number, step in enumerate(workflow["steps"], start=1):
        optional = " (optional)" if step.get("optional") else ""
        lines.append(f"Step {number}{optional}: {step['narration']} (target: {step['target']})")
    return "\n".join(lines)


def build_tools(watcher: ScreenWatcher, knowledge: KnowledgeClient) -> list[Any]:
    @function_tool
    async def get_current_page() -> str:
        """Find out which page of the product the customer is looking at right now.

        Call it every time the customer asks about their screen: it may have changed.
        """
        await watcher.refresh(announce=True)
        return describe_page(watcher)

    @function_tool
    async def read_screen() -> str:
        """List the buttons, menus and headings visible on the customer's screen right now.

        Call it again each time: the screen may have changed since last time.
        """
        await watcher.refresh(announce=True)
        if not watcher.sharing:
            return NOT_SHARING
        elements = watcher.current.visible_elements
        if not elements:
            return "No readable buttons or menus were found on the screen."
        return "Visible on screen (names exactly as shown): " + "; ".join(elements)

    @function_tool
    async def search_knowledge(question: str) -> str:
        """Search the product knowledge library. Use it to answer any question about the product.

        Args:
            question: the customer's question, in simple words.
        """
        try:
            return format_results(await knowledge.search(question))
        except KnowledgeError:
            return UNAVAILABLE

    @function_tool
    async def get_workflow(task: str) -> str:
        """Get the ordered steps of one task, for example "create an invoice".

        Args:
            task: the name of the task.
        """
        try:
            return format_workflow(await knowledge.workflow(task))
        except KnowledgeError:
            return UNAVAILABLE

    return [get_current_page, read_screen, search_knowledge, get_workflow]


TEAM_ASKED = (
    "A person from the team has been asked to join. Tell the customer in one short sentence: "
    "'I'm bringing in someone from our team.' Then keep helping while they wait."
)
TEAM_ALREADY = "A person from the team is already asked for or in the meeting. Do not call again."


def build_handoff_tool(ask_team: Callable[[], bool]) -> Any:
    """call_team: the AI's own way to ask for a person (the plain-code rules come first)."""

    @function_tool
    async def call_team() -> str:
        """Ask a person from the support team to join this meeting.

        Use it only when the customer clearly needs a human: a problem with their own account,
        payment or contract with the company, or you tried and cannot help. Never for normal
        product questions.
        """
        return TEAM_ASKED if ask_team() else TEAM_ALREADY

    return call_team
