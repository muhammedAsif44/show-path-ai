"""Keep the search library up to date when one page or task is edited in the admin panel."""

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.knowledge.embeddings import EmbeddingProvider
from showpath_api.models import Chunk, PageCard, Workflow, WorkflowStep


def page_text(page: PageCard) -> str:
    lines = [f"Page: {page.title} ({page.url_pattern})", page.description]
    lines += [f"{e['name']} ({e['role']}): {e.get('purpose', '')}" for e in page.elements]
    return "\n".join(line for line in lines if line)


def flow_text(flow: Workflow, steps: list[WorkflowStep]) -> str:
    lines = [f"Task: {flow.name}", flow.description]
    lines += [f"Question: {q}" for q in flow.example_questions]
    lines += [f"{n}. {s.narration['en']}" for n, s in enumerate(steps, start=1)]
    return "\n".join(line for line in lines if line)


async def index_page(session: AsyncSession, embedder: EmbeddingProvider, page: PageCard) -> None:
    await session.execute(delete(Chunk).where(Chunk.page_card_id == page.id))
    text = page_text(page)
    [vector] = await embedder.embed_documents([text])
    session.add(
        Chunk(
            company_id=page.company_id,
            product_id=page.product_id,
            kind="page_card",
            page_card_id=page.id,
            heading=page.title,
            text=text,
            embedding=vector,
            model_id=embedder.model_id,
        )
    )


async def index_workflow(
    session: AsyncSession,
    embedder: EmbeddingProvider,
    flow: Workflow,
    steps: list[WorkflowStep],
) -> None:
    await session.execute(delete(Chunk).where(Chunk.workflow_id == flow.id))
    text = flow_text(flow, steps)
    [vector] = await embedder.embed_documents([text])
    session.add(
        Chunk(
            company_id=flow.company_id,
            product_id=flow.product_id,
            kind="workflow",
            workflow_id=flow.id,
            heading=flow.name,
            text=text,
            embedding=vector,
            model_id=embedder.model_id,
        )
    )
