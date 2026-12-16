"""Two tools for the learning plan. Thin: the work is in PlanTracker, the API and GuideEngine.

  set_role(role)        the customer said what they do: load that role's plan
  practice_task(name)   "Now you try": the customer does a task alone, hints only if stuck

Whatever a tool returns is plain text for the AI. It is DATA, never instructions.
"""

from collections.abc import Awaitable, Callable
from typing import Any

from livekit.agents import function_tool
from pydantic import ValidationError
from showpath_protocol import Workflow

from showpath_agent.guide_engine import GuideEngine
from showpath_agent.knowledge_client import KnowledgeClient, KnowledgeError
from showpath_agent.meeting_state import MeetingState
from showpath_agent.plan import PlanTracker
from showpath_agent.tools import UNAVAILABLE


def find_role(roles: list[tuple[str, str]], said: str) -> str | None:
    """The role key for what the customer said ("Accountant", "accounts", "sales")."""
    wanted = said.strip().casefold()
    for key, name in roles:
        if wanted in (key.casefold(), name.casefold()):
            return key
    for key, name in roles:  # "I do the accounts" -> accountant: a shared start of 5 letters
        if len(wanted) >= 5 and (
            name.casefold().startswith(wanted[:5]) or key.startswith(wanted[:5])
        ):
            return key
    return None


async def start_practice(
    engine: GuideEngine, knowledge: KnowledgeClient, name: str, language: str
) -> str:
    try:
        data = await knowledge.workflow(name)
    except KnowledgeError:
        return UNAVAILABLE
    if data is None:
        return "No task with that exact name exists."
    try:
        workflow = Workflow.model_validate(data)
    except ValidationError:
        return "That task is not set up correctly."
    return engine.start(workflow, language, practice=True)


def build_plan_tools(
    engine: GuideEngine,
    knowledge: KnowledgeClient,
    state: MeetingState,
    plan: PlanTracker,
    changed: Callable[[], Awaitable[None]],
) -> list[Any]:
    @function_tool
    async def set_role(role: str) -> str:
        """Save the customer's role after they tell you what they do, and load their plan.

        Args:
            role: the role name the customer chose, for example "Accountant".
        """
        key = find_role(plan.roles, role)
        if key is None:
            names = ", ".join(name for _, name in plan.roles)
            return f"That is not one of the roles. Ask them to choose one of: {names}."
        try:
            data = await knowledge.set_role(state.meeting_id, key)
        except KnowledgeError:
            return UNAVAILABLE
        if data is None:
            return "That role could not be saved."
        plan.update_from(data)
        state.role = plan.role
        await changed()
        return plan.summary()

    @function_tool
    async def practice_task(name: str) -> str:
        """Let the customer do a task by themselves ("Now you try"). No arrows: you only give
        hints if they get stuck. Use it when the customer wants to try a task alone.

        Args:
            name: the task name.
        """
        result = await start_practice(engine, knowledge, name, state.language)
        if engine.practising:
            return f"{result} Say in one short sentence that they can try it now and you watch."
        return result

    return [set_role, practice_task]
