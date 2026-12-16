"""Tasks ("workflows"): ordered steps, each on a page and a button."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.knowledge.embeddings import EmbeddingProvider, get_embedding_provider
from showpath_api.knowledge.reindex import index_workflow
from showpath_api.models import PageCard, Product, Workflow, WorkflowStep
from showpath_api.routes.pages import make_key
from showpath_api.schemas.admin import WorkflowBody, WorkflowOut
from showpath_api.security import (
    EVERYONE,
    KNOWLEDGE_WRITERS,
    Db,
    Member,
    owned_product,
    require_role,
)

router = APIRouter(prefix="/products/{product_id}/workflows", tags=["workflows"])

Reader = Annotated[Member, Depends(require_role(*EVERYONE))]
Writer = Annotated[Member, Depends(require_role(*KNOWLEDGE_WRITERS))]
Embedder = Annotated[EmbeddingProvider, Depends(get_embedding_provider)]


async def _flow(session: AsyncSession, product_id: uuid.UUID, flow_id: uuid.UUID) -> Workflow:
    flow = await session.get(Workflow, flow_id)
    if flow is None or flow.product_id != product_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    return flow


async def _out(session: AsyncSession, flow: Workflow) -> WorkflowOut:
    steps = await session.scalars(
        select(WorkflowStep)
        .where(WorkflowStep.workflow_id == flow.id)
        .order_by(WorkflowStep.step_order)
    )
    return WorkflowOut.model_validate(
        {
            "id": flow.id,
            "key": flow.key,
            "name": flow.name,
            "description": flow.description,
            "example_questions": flow.example_questions,
            "steps": [
                {
                    "page_id": s.page_id,
                    "target": {"text": s.target["text"], "role": s.target["role"]},
                    "narration": s.narration,
                    "optional": s.optional,
                }
                for s in steps
                if s.page_id is not None  # its page was deleted: the step must be added again
            ],
        }
    )


async def _save(
    session: AsyncSession,
    embedder: EmbeddingProvider,
    product: Product,
    flow: Workflow,
    body: WorkflowBody,
) -> None:
    """Replace the task and all its steps, then rebuild its search row."""
    page_ids = set(
        await session.scalars(select(PageCard.id).where(PageCard.product_id == product.id))
    )
    if any(step.page_id not in page_ids for step in body.steps):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A step uses an unknown page")
    flow.name, flow.description = body.name, body.description
    flow.example_questions = list(body.example_questions)
    session.add(flow)
    await session.flush()
    # Keep extra target hints (from seed files) for steps whose button did not change.
    old = await session.scalars(select(WorkflowStep).where(WorkflowStep.workflow_id == flow.id))
    hints = {(s.target["text"], s.target["role"]): s.target for s in old}
    await session.execute(delete(WorkflowStep).where(WorkflowStep.workflow_id == flow.id))
    steps = [
        WorkflowStep(
            company_id=product.company_id,
            product_id=product.id,
            workflow_id=flow.id,
            step_order=order,
            key=f"step-{order}",
            page_id=step.page_id,
            target=hints.get((step.target.text, step.target.role), step.target.model_dump()),
            narration={k: v for k, v in step.narration.model_dump().items() if v},
            optional=step.optional,
        )
        for order, step in enumerate(body.steps, start=1)
    ]
    session.add_all(steps)
    await index_workflow(session, embedder, flow, steps)
    await session.flush()


@router.get("")
async def list_workflows(
    product_id: uuid.UUID, member: Reader, session: Db
) -> list[dict[str, str]]:
    await owned_product(session, product_id, member)
    rows = await session.scalars(
        select(Workflow).where(Workflow.product_id == product_id).order_by(Workflow.name)
    )
    return [
        {"id": str(w.id), "key": w.key, "name": w.name, "description": w.description} for w in rows
    ]


@router.get("/{workflow_id}")
async def read_workflow(
    product_id: uuid.UUID, workflow_id: uuid.UUID, member: Reader, session: Db
) -> WorkflowOut:
    await owned_product(session, product_id, member)
    return await _out(session, await _flow(session, product_id, workflow_id))


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_workflow(
    product_id: uuid.UUID, body: WorkflowBody, member: Writer, session: Db, embedder: Embedder
) -> WorkflowOut:
    product = await owned_product(session, product_id, member)
    taken = set(
        await session.scalars(select(Workflow.key).where(Workflow.product_id == product.id))
    )
    flow = Workflow(
        id=uuid.uuid4(),
        company_id=product.company_id,
        product_id=product.id,
        key=make_key(body.name, taken),
    )
    await _save(session, embedder, product, flow, body)
    out = await _out(session, flow)
    await session.commit()
    return out


@router.put("/{workflow_id}")
async def update_workflow(
    product_id: uuid.UUID,
    workflow_id: uuid.UUID,
    body: WorkflowBody,
    member: Writer,
    session: Db,
    embedder: Embedder,
) -> WorkflowOut:
    product = await owned_product(session, product_id, member)
    flow = await _flow(session, product_id, workflow_id)
    await _save(session, embedder, product, flow, body)
    out = await _out(session, flow)
    await session.commit()
    return out


@router.delete("/{workflow_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_workflow(
    product_id: uuid.UUID, workflow_id: uuid.UUID, member: Writer, session: Db
) -> None:
    await owned_product(session, product_id, member)
    await session.delete(await _flow(session, product_id, workflow_id))
    await session.commit()
