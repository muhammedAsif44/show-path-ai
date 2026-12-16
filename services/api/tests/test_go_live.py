"""Test the AI, then go live."""

import uuid

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import ADMIN_KEY, INTERNAL_TOKEN
from tests.helpers import make_product
from tests.test_auth import sign_in

AGENT = {"Authorization": f"Bearer {INTERNAL_TOKEN}"}


async def test_questions_run_result_and_go_live(client: AsyncClient, session: AsyncSession) -> None:
    product = await make_product(session, live=False)
    base = f"/products/{product.id}"
    await sign_in(client, session, product, "owner")
    link = {"customer_name": "R", "customer_email": "r@example.com"}

    assert (await client.post(f"{base}/invites", json=link)).status_code == 409
    staff = {"product_slug": product.slug, **link}
    refused = await client.post("/invites", json=staff, headers={"X-Admin-Key": ADMIN_KEY})
    assert refused.status_code == 409
    assert (await client.put(f"{base}/live", json={"live": True})).status_code == 409

    two = {"question": "What is this?", "facts": ["a"], "not_sure": True}
    assert (await client.post(f"{base}/questions", json=two)).status_code == 422
    assert (await client.post(f"{base}/evals")).status_code == 409  # not enough questions
    for n in range(5):
        body = {"question": f"Wifi password {n}?", "not_sure": True}
        assert (await client.post(f"{base}/questions", json=body)).status_code == 201
    assert (await client.post(f"{base}/evals")).status_code == 202
    assert (await client.post(f"{base}/evals")).status_code == 409  # already waiting

    claimed = (await client.post("/internal/evals/claim", headers=AGENT)).json()
    assert len(claimed["questions"]) == 5
    assert (await client.post("/internal/evals/claim", headers=AGENT)).json() is None
    score = {"name": "not_sure_correct", "passed": 5, "total": 5, "minimum": 0.9, "ok": True}
    result = {"product_id": str(product.id), "status": "done", "passed": True, "scores": [score]}
    url = f"/internal/evals/{claimed['run_id']}/result"
    assert (await client.post(url, json=result, headers=AGENT)).status_code == 204

    assert (await client.get(f"{base}/evals")).json()[0]["passed"] is True
    assert (await client.put(f"{base}/live", json={"live": True})).status_code == 204
    assert (await client.get("/products")).json()[0]["is_live"] is True
    assert (await client.post(f"{base}/invites", json=link)).status_code == 201


async def test_editor_cannot_go_live_and_worker_needs_the_token(
    client: AsyncClient, session: AsyncSession
) -> None:
    product = await make_product(session)
    await sign_in(client, session, product, "editor")
    url = f"/products/{product.id}/live"
    assert (await client.put(url, json={"live": False})).status_code == 403
    assert (await client.post("/internal/evals/claim")).status_code == 401
    result = {"product_id": str(uuid.uuid4()), "status": "failed"}
    wrong = await client.post(f"/internal/evals/{uuid.uuid4()}/result", json=result, headers=AGENT)
    assert wrong.status_code == 404


async def test_usage_is_saved_on_the_meeting(client: AsyncClient, session: AsyncSession) -> None:
    product = await make_product(session)
    await sign_in(client, session, product, "owner")
    base = f"/products/{product.id}"
    link = {"customer_name": "R", "customer_email": "r@example.com"}
    code = (await client.post(f"{base}/invites", json=link)).json()["code"]
    join = {"invite_code": code, "language": "en", "role": "sales"}
    meeting_id = (await client.post("/meetings", json=join)).json()["meeting_id"]
    body = {"product_id": str(product.id), "usage": {"avatar_minutes": 1.5}}
    url = f"/internal/meetings/{meeting_id}/usage"
    assert (await client.post(url, json=body, headers=AGENT)).status_code == 204
    [row] = (await client.get(f"{base}/meetings")).json()
    assert row["usage"] == {"avatar_minutes": 1.5}
    avatar = {"avatar": "simli", "avatar_id": "face-1"}
    assert (await client.put(f"{base}/presenter", json=avatar)).status_code == 200
