"""The customer's learning plan inside one meeting. Plain code, no AI.

- load(): ask the API for the plan and the saved progress (from earlier meetings too).
- The first item that is not done is "now". The browser's Plan tab gets a plan.update message.
- A taught task is saved as "taught"; a task the customer then did alone ("Now you try") as "done".
  The next meeting starts at the first item that is not done.

The API decides what is saved; this class only keeps a copy for the meeting.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from showpath_protocol import PlanUpdateMessage, parse_message

from showpath_agent.messaging import _envelope

SaveState = Callable[[str, str], Awaitable[str]]  # item id, state -> the state the API kept


@dataclass
class Item:
    id: str
    workflow: str
    title: str
    state: str  # todo | taught | done


class PlanTracker:
    def __init__(self) -> None:
        self.role: str | None = None
        self.role_name: str | None = None
        self.roles: list[tuple[str, str]] = []
        self.items: list[Item] = []
        self.loaded = False

    def update_from(self, data: dict[str, Any]) -> None:
        self.loaded = True
        self.role = data.get("role")
        self.role_name = data.get("role_name")
        self.roles = [(r["key"], r["name"]) for r in data.get("roles") or []]
        self.items = [
            Item(id=str(i["id"]), workflow=i["workflow"], title=i["title"], state=i["state"])
            for i in data.get("items") or []
        ]

    @property
    def current(self) -> Item | None:
        """The first item that is not done (where this meeting continues)."""
        return next((i for i in self.items if i.state != "done"), None)

    def item_for(self, workflow: str) -> Item | None:
        return next((i for i in self.items if i.workflow == workflow), None)

    def message(self) -> PlanUpdateMessage:
        now = self.current
        items = [
            {
                "id": i.id,
                "title": i.title,
                "state": "done" if i.state == "done" else ("active" if i is now else "todo"),
            }
            for i in self.items
        ]
        message = parse_message(
            {**_envelope(), "type": "plan.update", "plan_id": self.role or "none", "items": items}
        )
        assert isinstance(message, PlanUpdateMessage)
        return message

    async def mark(self, workflow: str, state: str, save: SaveState) -> Item | None:
        """Save a new state for the plan item of this task. None if the task is not in the plan."""
        item = self.item_for(workflow)
        if item is None:
            return None
        item.state = await save(item.id, state)
        return item

    def summary(self) -> str:
        """For the AI's instructions: who the customer is and where the plan stands."""
        if not self.loaded:
            return ""
        if self.role is None:
            names = ", ".join(name for _, name in self.roles)
            return (
                "The customer's role is not known. Early in the meeting, ask in one short "
                f"sentence which of these they are: {names}. Then call set_role."
            )
        if not self.items:
            return f"The customer is a {self.role_name}. There is no learning plan for this role."
        done = sum(1 for i in self.items if i.state == "done")
        now = self.current
        if now is None:
            return (
                f"The customer is a {self.role_name} and has finished all {len(self.items)} tasks "
                "of their plan. Congratulate them and answer their questions."
            )
        return (
            f"The customer is a {self.role_name}. Learning plan: {done} of {len(self.items)} "
            f"tasks done. Next task: '{now.title}' (task name {now.workflow}). Offer to start it "
            "with start_workflow. After the guide finishes it, the customer will try it alone."
        )
