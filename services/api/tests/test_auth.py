import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.models import Membership, Product, User
from showpath_api.services import auth
from tests.helpers import make_product

PASSWORD = "correct horse battery"
CSRF = {"X-Requested-With": "showpath"}
PNG = b"\x89PNG\r\n\x1a\nfake"


@pytest.fixture(autouse=True)
def forget_failed_logins() -> None:
    auth._failures.clear()


async def make_user(session: AsyncSession, product: Product, role: str) -> str:
    email = f"{role}-{uuid.uuid4().hex[:6]}@example.com"
    user = User(email=email, name=role, password_hash=auth.hash_password(PASSWORD))
    session.add(user)
    await session.flush()
    session.add(Membership(user_id=user.id, company_id=product.company_id, role=role))
    await session.commit()
    return email


async def sign_in(client: AsyncClient, session: AsyncSession, product: Product, role: str) -> None:
    client.cookies.clear()
    email = await make_user(session, product, role)
    response = await client.post(
        "/auth/login", json={"email": email, "password": PASSWORD}, headers=CSRF
    )
    assert response.status_code == 200, response.text
    client.headers.update(CSRF)


async def test_login_me_logout(client: AsyncClient, session: AsyncSession) -> None:
    product = await make_product(session)
    assert (await client.get("/auth/me")).status_code == 401
    await sign_in(client, session, product, "owner")
    assert (await client.get("/auth/me")).json()["role"] == "owner"
    assert (await client.post("/auth/logout")).status_code == 204
    assert (await client.get("/auth/me")).status_code == 401


async def test_wrong_password_is_blocked_after_five_tries(
    client: AsyncClient, session: AsyncSession
) -> None:
    email = await make_user(session, await make_product(session), "owner")
    body = {"email": email, "password": "wrong password"}
    for _ in range(5):
        assert (await client.post("/auth/login", json=body, headers=CSRF)).status_code == 401
    good = {"email": email, "password": PASSWORD}
    assert (await client.post("/auth/login", json=good, headers=CSRF)).status_code == 429


async def test_changes_need_the_csrf_header(client: AsyncClient, session: AsyncSession) -> None:
    product = await make_product(session)
    await sign_in(client, session, product, "owner")
    del client.headers["X-Requested-With"]
    assert (await client.post("/auth/logout")).status_code == 403


async def test_support_reads_knowledge_but_cannot_edit(
    client: AsyncClient, session: AsyncSession
) -> None:
    product = await make_product(session)
    base = f"/products/{product.id}"
    await sign_in(client, session, product, "editor")
    page = await client.post(f"{base}/pages", json={"title": "Bookings", "url_pattern": "/b"})
    assert page.status_code == 201, page.text
    step = {
        "page_id": page.json()["id"],
        "target": {"text": "New", "role": "button"},
        "narration": {"en": "Press New."},
    }
    flow_body = {"name": "Create booking", "steps": [step]}
    flow = await client.post(f"{base}/workflows", json=flow_body)
    assert flow.status_code == 201, flow.text
    assert (await client.get("/team")).status_code == 403

    await sign_in(client, session, product, "support")
    url = f"{base}/workflows/{flow.json()['id']}"
    assert (await client.get(url)).status_code == 200
    assert (await client.put(url, json=flow_body)).status_code == 403
    assert (await client.delete(url)).status_code == 403
    assert (
        await client.post(f"{base}/documents", files={"file": ("a.md", b"# x")})
    ).status_code == 403
    assert (await client.put(f"{base}/presenter", json={})).status_code == 403
    assert (await client.get(f"{base}/meetings")).status_code == 200


async def test_other_companies_see_nothing(client: AsyncClient, session: AsyncSession) -> None:
    mine = await make_product(session, "mine")
    other = await make_product(session, "other")
    await sign_in(client, session, mine, "owner")
    assert [p["slug"] for p in (await client.get("/products")).json()] == ["mine"]
    for path in ("pages", "workflows", "documents", "presenter", "meetings"):
        assert (await client.get(f"/products/{other.id}/{path}")).status_code == 404


async def test_team_invite_works_once(client: AsyncClient, session: AsyncSession) -> None:
    product = await make_product(session)
    await sign_in(client, session, product, "admin")
    body = {"email": "new@example.com", "role": "owner"}
    assert (await client.post("/team/invites", json=body)).status_code == 403
    invite = await client.post("/team/invites", json={**body, "role": "support"})
    code = invite.json()["link"].split("#")[1]
    client.cookies.clear()
    accept = {"code": code, "name": "New", "password": PASSWORD}
    first = await client.post("/auth/accept-invite", json=accept, headers=CSRF)
    assert first.status_code == 200 and first.json()["role"] == "support"
    again = await client.post("/auth/accept-invite", json=accept, headers=CSRF)
    assert again.status_code == 404


async def test_last_owner_stays(client: AsyncClient, session: AsyncSession) -> None:
    product = await make_product(session)
    await sign_in(client, session, product, "owner")
    [me] = (await client.get("/team")).json()
    response = await client.patch(f"/team/{me['user_id']}", json={"role": "admin"})
    assert response.status_code == 409


async def test_product_presenter_invite_and_images(
    client: AsyncClient, session: AsyncSession
) -> None:
    await sign_in(client, session, await make_product(session), "owner")
    body = {"name": "Demo", "slug": "demo", "domains": ["demo.test"]}
    created = await client.post("/products", json=body)
    assert created.status_code == 201
    assert (await client.post("/products", json=body)).status_code == 409
    base = f"/products/{created.json()['id']}"
    bad = await client.put(f"{base}/logo", files={"file": ("a.png", b"<svg/>")})
    assert bad.status_code == 415
    assert (await client.put(f"{base}/logo", files={"file": ("a.png", PNG)})).status_code == 200
    assert (await client.get(f"{base}/logo")).content == PNG
    assert (await client.get(f"{base}/presenter")).json()["name"] == "Maya"
    saved = await client.put(f"{base}/presenter", json={"name": "Asha", "tone": "formal"})
    assert saved.status_code == 200
    assert (await client.get(f"{base}/presenter")).json()["name"] == "Asha"
    invite = await client.post(
        f"{base}/invites", json={"customer_name": "R", "customer_email": "r@example.com"}
    )
    assert invite.status_code == 201 and "/join/" in invite.json()["join_url"]


async def test_document_list_reprocess_delete(client: AsyncClient, session: AsyncSession) -> None:
    product = await make_product(session)
    await sign_in(client, session, product, "editor")
    base = f"/products/{product.id}/documents"
    doc = (await client.post(base, files={"file": ("a.md", b"# x\ny")})).json()
    assert [d["id"] for d in (await client.get(base)).json()] == [doc["id"]]
    assert (await client.post(f"{base}/{doc['id']}/reprocess")).status_code == 202
    assert (await client.delete(f"{base}/{doc['id']}")).status_code == 204
    assert (await client.get(base)).json() == []
