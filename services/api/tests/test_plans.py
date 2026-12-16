"""Learning plans: build a plan, save progress, continue in the next meeting."""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.models import Workflow
from showpath_api.plans_ai import keep_known
from showpath_api.schemas.plans import PlanDraft
from tests.conftest import INTERNAL_TOKEN
from tests.helpers import make_product
from tests.test_auth import sign_in

AGENT = {"Authorization": f"Bearer {INTERNAL_TOKEN}"}


async def _workflows(
    session: AsyncSession, product_id: uuid.UUID, company_id: uuid.UUID
) -> list[Workflow]:
    from showpath_api.db.session import set_company

    await set_company(session, company_id)
    rows = [
        Workflow(company_id=company_id, product_id=product_id, key=k, name=n)
        for k, n in (
            ("new_booking", "Make a booking"),
            ("check_in", "Check a guest in"),
            ("invoice", "Make an invoice"),
        )
    ]
    session.add_all(rows)
    await session.commit()
    return rows


async def _join(client: AsyncClient, base: str, email: str = "ravi@example.com") -> str:
    link = {"customer_name": "Ravi", "customer_email": email}
    code = (await client.post(f"{base}/invites", json=link)).json()["code"]
    join = {"invite_code": code, "language": "en", "role": "accountant"}
    response = await client.post("/meetings", json=join)
    assert response.status_code == 201, response.text
    return str(response.json()["meeting_id"])


async def _end(session: AsyncSession, meeting_id: str) -> None:
    from sqlalchemy import text

    await session.execute(
        text("UPDATE meetings SET status = 'ended' WHERE id = :id"), {"id": meeting_id}
    )
    await session.commit()


async def test_plan_progress_is_saved_and_continues_next_meeting(
    client: AsyncClient, session: AsyncSession
) -> None:
    product = await make_product(session)
    await sign_in(client, session, product, "owner")
    base = f"/products/{product.id}"
    flows = await _workflows(session, product.id, product.company_id)

    # A new product has no roles here (made by the helper), so add one through the API.
    role = await client.post(f"{base}/roles", json={"key": "accountant", "name": "Accountant"})
    assert role.status_code == 201
    role_id = role.json()["id"]
    plan_url = f"{base}/roles/{role_id}/plan"
    saved = await client.put(plan_url, json={"workflow_ids": [str(w.id) for w in flows]})
    assert [i["workflow_key"] for i in saved.json()] == ["new_booking", "check_in", "invoice"]

    meeting = await _join(client, base)
    url = f"/internal/meetings/{meeting}/plan?product_id={product.id}"
    plan = (await client.get(url, headers=AGENT)).json()
    assert plan["role"] == "accountant"
    assert [i["state"] for i in plan["items"]] == ["todo", "todo", "todo"]

    # Finish two items in the first meeting, then leave.
    for item in plan["items"][:2]:
        progress = f"/internal/meetings/{meeting}/progress/{item['id']}"
        body = {"product_id": str(product.id), "state": "done"}
        assert (await client.put(progress, json=body, headers=AGENT)).json() == {"state": "done"}
    # Done never goes back to taught.
    back = {"product_id": str(product.id), "state": "taught"}
    first = f"/internal/meetings/{meeting}/progress/{plan['items'][0]['id']}"
    assert (await client.put(first, json=back, headers=AGENT)).json() == {"state": "done"}
    await _end(session, meeting)

    # Rejoin with a new invite (same email, other case): it continues at item 3.
    again = await _join(client, base, "RAVI@example.com")
    url = f"/internal/meetings/{again}/plan?product_id={product.id}"
    plan = (await client.get(url, headers=AGENT)).json()
    assert [i["state"] for i in plan["items"]] == ["done", "done", "todo"]

    # Reordering keeps progress; removing an item drops it from the plan.
    order = [str(flows[2].id), str(flows[0].id)]
    assert (await client.put(plan_url, json={"workflow_ids": order})).status_code == 200
    plan = (await client.get(url, headers=AGENT)).json()
    assert [(i["workflow"], i["state"]) for i in plan["items"]] == [
        ("invoice", "todo"),
        ("new_booking", "done"),
    ]
    assert (await client.get(f"{base}/roles")).json()[0]["items"] == 2


async def test_unknown_role_is_asked_then_set(client: AsyncClient, session: AsyncSession) -> None:
    product = await make_product(session)
    await sign_in(client, session, product, "owner")
    base = f"/products/{product.id}"
    link = {"customer_name": "R", "customer_email": "r@example.com"}
    code = (await client.post(f"{base}/invites", json=link)).json()["code"]
    lookup = (await client.post("/invites/lookup", json={"code": code})).json()
    assert [r["key"] for r in lookup["roles"]] == ["accountant", "sales", "admin"]  # defaults

    bad = await client.post(
        "/meetings", json={"invite_code": code, "language": "en", "role": "pilot"}
    )
    assert bad.status_code == 422
    join = {"invite_code": code, "language": "en", "role": "other"}
    meeting = (await client.post("/meetings", json=join)).json()["meeting_id"]
    plan = (
        await client.get(
            f"/internal/meetings/{meeting}/plan?product_id={product.id}", headers=AGENT
        )
    ).json()
    assert plan["role"] is None and plan["items"] == []

    role_url = f"/internal/meetings/{meeting}/role"
    wrong = {"product_id": str(product.id), "role": "pilot"}
    assert (await client.put(role_url, json=wrong, headers=AGENT)).status_code == 422
    await client.post(f"{base}/roles", json={"key": "sales", "name": "Sales"})
    right = {"product_id": str(product.id), "role": "sales"}
    plan = (await client.put(role_url, json=right, headers=AGENT)).json()
    assert plan["role"] == "sales" and plan["role_name"] == "Sales"


async def test_plan_rules(client: AsyncClient, session: AsyncSession) -> None:
    product = await make_product(session)
    other = await make_product(session, slug="other")
    flows = await _workflows(session, other.id, other.company_id)
    await sign_in(client, session, product, "editor")
    base = f"/products/{product.id}"
    assert (
        await client.post(f"{base}/roles", json={"key": "other", "name": "X"})
    ).status_code == 422
    role_id = (
        await client.post(f"{base}/roles", json={"key": "frontdesk", "name": "Front desk"})
    ).json()["id"]
    assert (
        await client.post(f"{base}/roles", json={"key": "frontdesk", "name": "Y"})
    ).status_code == 409
    # Another company's task cannot be put in this plan.
    body = {"workflow_ids": [str(flows[0].id)]}
    assert (await client.put(f"{base}/roles/{role_id}/plan", json=body)).status_code == 422
    assert (await client.post(f"{base}/roles/{role_id}/plan/draft")).status_code == 409
    assert (
        await client.get(f"/internal/meetings/{uuid.uuid4()}/plan?product_id={product.id}")
    ).status_code == 401


@pytest.mark.parametrize(
    ("picked", "expected"),
    [
        (["check_in", "invented", "check_in", "new_booking"], ["check_in", "new_booking"]),
        ([], []),
    ],
)
def test_ai_draft_keeps_only_real_tasks(picked: list[str], expected: list[str]) -> None:
    flows = [Workflow(key=k, name=k) for k in ("new_booking", "check_in")]
    draft = PlanDraft.model_validate({"items": [{"workflow": k, "why": "x"} for k in picked]})
    assert [w.key for w, _ in keep_known(draft, flows)] == expected
