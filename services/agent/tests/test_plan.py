"""The meeting's learning plan: where it continues, what the Plan tab shows, saving progress."""

from showpath_agent.plan import PlanTracker
from showpath_agent.plan_tools import find_role

ROLES = [{"key": "accountant", "name": "Accountant"}, {"key": "frontdesk", "name": "Front desk"}]


def tracker(states: list[str]) -> PlanTracker:
    plan = PlanTracker()
    plan.update_from(
        {
            "role": "accountant",
            "role_name": "Accountant",
            "roles": ROLES,
            "items": [
                {"id": f"i{n}", "workflow": f"task{n}", "title": f"Task {n}", "state": s}
                for n, s in enumerate(states)
            ],
        }
    )
    return plan


def test_continues_at_the_first_item_that_is_not_done() -> None:
    plan = tracker(["done", "taught", "todo"])
    assert plan.current is not None and plan.current.workflow == "task1"
    message = plan.message()
    assert [i.state for i in message.items] == ["done", "active", "todo"]
    assert "1 of 3 tasks done" in plan.summary() and "task1" in plan.summary()


def test_all_done_and_unknown_role() -> None:
    assert "finished all 2 tasks" in tracker(["done", "done"]).summary()
    assert PlanTracker().summary() == ""  # not loaded yet: nothing for the AI
    unknown = PlanTracker()
    unknown.update_from({"role": None, "roles": ROLES, "items": []})
    assert "Accountant, Front desk" in unknown.summary() and "set_role" in unknown.summary()


async def test_mark_saves_through_the_api_and_moves_on() -> None:
    plan = tracker(["todo", "todo"])
    calls: list[tuple[str, str]] = []

    async def save(item_id: str, state: str) -> str:
        calls.append((item_id, state))
        return state

    await plan.mark("task0", "taught", save)
    assert plan.current is not None and plan.current.id == "i0"  # taught is not done
    await plan.mark("task0", "done", save)
    assert plan.current is not None and plan.current.id == "i1"
    assert await plan.mark("not-in-plan", "done", save) is None
    assert calls == [("i0", "taught"), ("i0", "done")]


def test_find_role_from_what_the_customer_said() -> None:
    roles = [("accountant", "Accountant"), ("frontdesk", "Front desk")]
    assert find_role(roles, "front desk") == "frontdesk"
    assert find_role(roles, "Accounts") == "accountant"
    assert find_role(roles, "pilot") is None
