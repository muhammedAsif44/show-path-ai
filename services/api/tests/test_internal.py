import uuid

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tests.conftest import INTERNAL_TOKEN
from tests.helpers import make_product
from tests.knowledge_helpers import add_document_chunks, add_pages_and_workflow

AUTH = {"Authorization": f"Bearer {INTERNAL_TOKEN}"}


async def test_internal_endpoints_need_the_service_token(
    client: AsyncClient, session: AsyncSession
) -> None:
    product = await make_product(session)
    body = {"product_id": str(product.id), "question": "invoice"}
    assert (await client.post("/internal/knowledge/search", json=body)).status_code == 401
    wrong = {"Authorization": "Bearer nope"}
    assert (
        await client.post("/internal/knowledge/search", json=body, headers=wrong)
    ).status_code == 401
    basic = {"Authorization": f"Basic {INTERNAL_TOKEN}"}
    assert (
        await client.post("/internal/knowledge/search", json=body, headers=basic)
    ).status_code == 401
    assert (
        await client.post("/internal/knowledge/search", json=body, headers=AUTH)
    ).status_code == 200


async def test_search_endpoint(
    client: AsyncClient, session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
) -> None:
    product = await make_product(session)
    await add_document_chunks(
        sessions, product, "help.md", ["Your GSTIN is under Settings.", "Invoices live in Sales."]
    )
    response = await client.post(
        "/internal/knowledge/search",
        headers=AUTH,
        json={"product_id": str(product.id), "question": "Where is my GSTIN?"},
    )
    assert response.status_code == 200
    [first, *_] = response.json()["results"]
    assert first["text"] == "Your GSTIN is under Settings."
    assert first["source"]["filename"] == "help.md" and first["kind"] == "document"


async def test_search_unknown_product_and_bad_input(client: AsyncClient) -> None:
    unknown = {"product_id": str(uuid.uuid4()), "question": "x"}
    assert (
        await client.post("/internal/knowledge/search", json=unknown, headers=AUTH)
    ).status_code == 404
    empty = {"product_id": str(uuid.uuid4()), "question": "  "}
    assert (
        await client.post("/internal/knowledge/search", json=empty, headers=AUTH)
    ).status_code == 422


async def test_workflow_endpoint_returns_ordered_steps_in_protocol_format(
    client: AsyncClient, session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
) -> None:
    product = await make_product(session)
    await add_pages_and_workflow(sessions, product)
    for name in ("create-invoice", "Create Invoice"):
        response = await client.get(f"/internal/workflows/{product.id}/{name}", headers=AUTH)
        assert response.status_code == 200
        body = response.json()
        assert body["id"] == "create-invoice"
        assert [s["id"] for s in body["steps"]] == ["s1", "s2"]
        assert body["steps"][0]["page_id"] == "dashboard"
        assert body["steps"][1]["target"] == {"text": "New Invoice", "role": "button"}
        assert body["steps"][0]["optional"] is False
    missing = await client.get(f"/internal/workflows/{product.id}/nope", headers=AUTH)
    assert missing.status_code == 404


async def test_page_match_by_url_and_by_headings(
    client: AsyncClient, session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
) -> None:
    product = await make_product(session)
    await add_pages_and_workflow(sessions, product)

    async def match(**body: object) -> dict[str, object]:
        r = await client.post(
            "/internal/pages/match", headers=AUTH, json={"product_id": str(product.id), **body}
        )
        assert r.status_code == 200
        return r.json()  # type: ignore[no-any-return]

    assert (await match(url="https://localhost:3000/invoices?page=2"))["match"][
        "key"
    ] == "invoices-list"  # type: ignore[index]
    assert (await match(url="/invoices/123"))["match"]["key"] == "invoice-edit"  # type: ignore[index]
    assert (await match(headings=["Invoice details"]))["match"]["key"] == "invoice-edit"  # type: ignore[index]
    nothing = await match(url="/reports/tax", headings=["Tax report"])
    assert nothing == {"match": None, "score": None}
    bad = await client.post(
        "/internal/pages/match", headers=AUTH, json={"product_id": str(product.id)}
    )
    assert bad.status_code == 422


async def test_list_pages_returns_the_products_page_cards(
    client: AsyncClient, session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
) -> None:
    product = await make_product(session)
    await add_pages_and_workflow(sessions, product)
    url = f"/internal/pages/{product.id}"
    assert (await client.get(url)).status_code == 401
    body = (await client.get(url, headers=AUTH)).json()
    keys = [p["key"] for p in body["pages"]]
    assert "invoices-list" in keys and keys == sorted(keys)
    fields = {"key", "title", "headings", "description", "elements", "menu_path"}
    assert set(body["pages"][0]) == fields
    one = (await client.get(url, headers=AUTH, params={"limit": 1})).json()
    assert len(one["pages"]) == 1
    missing = await client.get(f"/internal/pages/{uuid.uuid4()}", headers=AUTH)
    assert missing.status_code == 404


async def test_workflow_lookup_forgives_wording(
    client: AsyncClient, session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
) -> None:
    product = await make_product(session)
    await add_pages_and_workflow(sessions, product)
    base = f"/internal/workflows/{product.id}/"
    ok = await client.get(base + "create invoice", headers=AUTH)
    assert ok.status_code == 200
    key = ok.json()["id"]
    for spelling in (key, key.upper(), key.replace("-", " "), key.replace("-", "_")):
        r = await client.get(base + spelling, headers=AUTH)
        assert r.status_code == 200 and r.json()["id"] == key
    assert (await client.get(base + "teleport the guest", headers=AUTH)).status_code == 404


async def test_product_can_be_found_by_slug(client: AsyncClient, session: AsyncSession) -> None:
    product = await make_product(session)
    url = f"/internal/products/{product.slug}"
    assert (await client.get(url)).status_code == 401
    body = (await client.get(url, headers=AUTH)).json()
    assert body == {"id": str(product.id), "name": product.name, "slug": product.slug}
    assert (await client.get("/internal/products/nope", headers=AUTH)).status_code == 404
