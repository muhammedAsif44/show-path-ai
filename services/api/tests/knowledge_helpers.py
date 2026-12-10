"""Put knowledge straight into the test database (without files or jobs)."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from showpath_api.db.session import set_company
from showpath_api.knowledge.embeddings import FakeEmbeddingProvider
from showpath_api.models import Chunk, Document, PageCard, Product, Workflow, WorkflowStep


async def add_document_chunks(
    sessions: async_sessionmaker[AsyncSession], product: Product, filename: str, texts: list[str]
) -> list[uuid.UUID]:
    fake = FakeEmbeddingProvider()
    vectors = await fake.embed_documents(texts)
    async with sessions() as s:
        await set_company(s, product.company_id)
        document = Document(
            company_id=product.company_id,
            product_id=product.id,
            filename=filename,
            file_key=f"k/{uuid.uuid4()}",
            content_type="text/markdown",
            size_bytes=1,
            status="ready",
        )
        s.add(document)
        await s.flush()
        chunks = [
            Chunk(
                company_id=product.company_id,
                product_id=product.id,
                kind="document",
                document_id=document.id,
                position=i,
                text=text,
                embedding=vector,
                model_id=fake.model_id,
            )
            for i, (text, vector) in enumerate(zip(texts, vectors, strict=True))
        ]
        s.add_all(chunks)
        await s.commit()
        return [c.id for c in chunks]


async def add_pages_and_workflow(
    sessions: async_sessionmaker[AsyncSession], product: Product
) -> None:
    async with sessions() as s:
        await set_company(s, product.company_id)
        dashboard = PageCard(
            company_id=product.company_id,
            product_id=product.id,
            key="dashboard",
            url_pattern="/",
            title="Dashboard",
            headings=["Overview"],
        )
        invoices = PageCard(
            company_id=product.company_id,
            product_id=product.id,
            key="invoices-list",
            url_pattern="/invoices",
            title="Invoices",
            headings=["All invoices"],
            description="List of invoices",
            elements=[{"name": "New Invoice", "role": "button", "purpose": "Start one"}],
        )
        invoice = PageCard(
            company_id=product.company_id,
            product_id=product.id,
            key="invoice-edit",
            url_pattern="/invoices/:id",
            title="Edit invoice",
            headings=["Invoice details"],
        )
        s.add_all([dashboard, invoices, invoice])
        await s.flush()
        flow = Workflow(
            company_id=product.company_id,
            product_id=product.id,
            key="create-invoice",
            name="Create invoice",
            description="Make a new invoice",
            example_questions=["How do I bill a customer?"],
        )
        s.add(flow)
        await s.flush()
        s.add_all(
            [
                WorkflowStep(
                    company_id=product.company_id,
                    product_id=product.id,
                    workflow_id=flow.id,
                    step_order=2,
                    key="s2",
                    page_id=invoices.id,
                    target={"text": "New Invoice", "role": "button"},
                    narration={"en": "Click New Invoice."},
                ),
                WorkflowStep(
                    company_id=product.company_id,
                    product_id=product.id,
                    workflow_id=flow.id,
                    step_order=1,
                    key="s1",
                    page_id=dashboard.id,
                    target={"text": "Sales", "role": "link"},
                    narration={"en": "Click Sales on the left."},
                ),
            ]
        )
        await s.commit()
