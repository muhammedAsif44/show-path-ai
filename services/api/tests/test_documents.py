import uuid

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import ADMIN_KEY, FakeQueue
from tests.helpers import make_product

ADMIN = {"X-Admin-Key": ADMIN_KEY}
MD = b"# Invoices\nCreate an invoice from Sales.\n"


async def upload(client: AsyncClient, product_id: uuid.UUID, name: str, data: bytes) -> object:
    return await client.post(
        f"/products/{product_id}/documents", files={"file": (name, data)}, headers=ADMIN
    )


async def test_upload_saves_the_file_and_starts_a_job(
    client: AsyncClient, session: AsyncSession, storage: object, queue: FakeQueue
) -> None:
    product = await make_product(session)
    response = await client.post(
        f"/products/{product.id}/documents", files={"file": ("guide.md", MD)}, headers=ADMIN
    )
    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "uploaded" and body["filename"] == "guide.md"
    assert body["size_bytes"] == len(MD) and body["chunks"] == 0
    doc_id = uuid.UUID(body["id"])
    assert queue.jobs == [(doc_id, product.company_id)]
    [key] = storage.files  # type: ignore[attr-defined]
    assert key == f"{product.company_id}/{product.id}/documents/{doc_id}.md"
    assert "guide" not in key  # the uploaded name never goes into the storage path


async def test_upload_needs_the_admin_key(client: AsyncClient, session: AsyncSession) -> None:
    product = await make_product(session)
    response = await client.post(f"/products/{product.id}/documents", files={"file": ("a.md", MD)})
    assert response.status_code == 401


async def test_wrong_type_too_big_empty_and_unknown_product(
    client: AsyncClient, session: AsyncSession, queue: FakeQueue
) -> None:
    product = await make_product(session)
    url = f"/products/{product.id}/documents"
    assert (
        await client.post(url, files={"file": ("a.exe", b"MZ")}, headers=ADMIN)
    ).status_code == 415
    big = b"x" * (1024 * 1024 + 1)  # the test settings allow 1 MB
    assert (await client.post(url, files={"file": ("a.md", big)}, headers=ADMIN)).status_code == 413
    assert (await client.post(url, files={"file": ("a.md", b"")}, headers=ADMIN)).status_code == 422
    missing = f"/products/{uuid.uuid4()}/documents"
    assert (
        await client.post(missing, files={"file": ("a.md", MD)}, headers=ADMIN)
    ).status_code == 404
    assert queue.jobs == []


async def test_strange_filenames_are_cleaned(client: AsyncClient, session: AsyncSession) -> None:
    product = await make_product(session)
    response = await client.post(
        f"/products/{product.id}/documents",
        files={"file": ("..\\..\\evil<script>.md", MD)},
        headers=ADMIN,
    )
    assert response.json()["filename"] == "evil_script_.md"


async def test_status_can_be_read_back_only_under_its_product(
    client: AsyncClient, session: AsyncSession
) -> None:
    product = await make_product(session)
    other = await make_product(session, slug="other")
    created = (
        await client.post(
            f"/products/{product.id}/documents", files={"file": ("a.md", MD)}, headers=ADMIN
        )
    ).json()
    ok = await client.get(f"/products/{product.id}/documents/{created['id']}", headers=ADMIN)
    assert ok.status_code == 200 and ok.json()["status"] == "uploaded"
    wrong = await client.get(f"/products/{other.id}/documents/{created['id']}", headers=ADMIN)
    assert wrong.status_code == 404
    unknown = await client.get(f"/products/{product.id}/documents/{uuid.uuid4()}", headers=ADMIN)
    assert unknown.status_code == 404
