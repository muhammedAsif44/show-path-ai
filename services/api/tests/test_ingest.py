import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from showpath_api.db.session import set_company
from showpath_api.knowledge.embeddings import FakeEmbeddingProvider
from showpath_api.knowledge.ingest import ingest_document
from showpath_api.knowledge.storage import MemoryStorage
from showpath_api.models import Chunk, Document, Product
from tests.files import make_blank_pdf
from tests.helpers import make_product

GUIDE = b"""# Invoices
Invoices are bills you send to customers.

## Create an invoice
1. Open Sales.
2. Click New Invoice.
3. Fill in the customer and click Save.
"""


async def add_document(
    sessions: async_sessionmaker[AsyncSession],
    storage: MemoryStorage,
    product: Product,
    name: str,
    data: bytes,
) -> uuid.UUID:
    document_id = uuid.uuid4()
    key = f"{product.company_id}/{product.id}/documents/{document_id}"
    await storage.put(key, data, "text/markdown")
    async with sessions() as s:
        await set_company(s, product.company_id)
        s.add(
            Document(
                id=document_id,
                company_id=product.company_id,
                product_id=product.id,
                filename=name,
                file_key=key,
                content_type="text/markdown",
                size_bytes=len(data),
            )
        )
        await s.commit()
    return document_id


async def read(
    sessions: async_sessionmaker[AsyncSession], product: Product, document_id: uuid.UUID
) -> tuple[Document, list[Chunk]]:
    async with sessions() as s:
        await set_company(s, product.company_id)
        document = await s.get(Document, document_id)
        chunks = (
            await s.scalars(
                select(Chunk).where(Chunk.document_id == document_id).order_by(Chunk.position)
            )
        ).all()
        assert document is not None
        return document, list(chunks)


async def test_markdown_becomes_ready_with_chunks(
    sessions: async_sessionmaker[AsyncSession],
    session: AsyncSession,
) -> None:
    storage, fake = MemoryStorage(), FakeEmbeddingProvider()
    product = await make_product(session)
    doc_id = await add_document(sessions, storage, product, "guide.md", GUIDE)

    assert await ingest_document(sessions, storage, fake, doc_id, product.company_id) == "ready"
    document, chunks = await read(sessions, product, doc_id)
    assert document.status == "ready" and document.error is None
    assert [c.heading for c in chunks] == ["Invoices", "Create an invoice"]
    assert "1. Open Sales.\n2. Click New Invoice." in chunks[1].text  # steps kept together
    assert all(c.kind == "document" and c.model_id == fake.model_id for c in chunks)
    assert all(len(c.embedding) == 384 for c in chunks)


async def test_running_again_replaces_chunks(
    sessions: async_sessionmaker[AsyncSession],
    session: AsyncSession,
) -> None:
    storage, fake = MemoryStorage(), FakeEmbeddingProvider()
    product = await make_product(session)
    doc_id = await add_document(sessions, storage, product, "guide.md", GUIDE)
    await ingest_document(sessions, storage, fake, doc_id, product.company_id)
    await ingest_document(sessions, storage, fake, doc_id, product.company_id)
    _, chunks = await read(sessions, product, doc_id)
    assert len(chunks) == 2


async def test_unreadable_file_fails_with_a_plain_reason(
    sessions: async_sessionmaker[AsyncSession],
    session: AsyncSession,
) -> None:
    storage, fake = MemoryStorage(), FakeEmbeddingProvider()
    product = await make_product(session)
    doc_id = await add_document(sessions, storage, product, "scan.pdf", make_blank_pdf())
    assert await ingest_document(sessions, storage, fake, doc_id, product.company_id) == "failed"
    document, chunks = await read(sessions, product, doc_id)
    assert document.status == "failed" and "No text found" in (document.error or "")
    assert chunks == []


async def test_unexpected_errors_fail_without_leaking_details(
    sessions: async_sessionmaker[AsyncSession],
    session: AsyncSession,
) -> None:
    class BrokenEmbedder(FakeEmbeddingProvider):
        async def embed_documents(self, texts: list[str]) -> list[list[float]]:
            raise RuntimeError("model crashed at /secret/path")

    storage = MemoryStorage()
    product = await make_product(session)
    doc_id = await add_document(sessions, storage, product, "guide.md", GUIDE)
    assert (
        await ingest_document(sessions, storage, BrokenEmbedder(), doc_id, product.company_id)
        == "failed"
    )
    document, _ = await read(sessions, product, doc_id)
    assert document.error == "Processing failed. Please upload the file again."


async def test_missing_document_is_ignored(sessions: async_sessionmaker[AsyncSession]) -> None:
    result = await ingest_document(
        sessions, MemoryStorage(), FakeEmbeddingProvider(), uuid.uuid4(), uuid.uuid4()
    )
    assert result == "missing"
