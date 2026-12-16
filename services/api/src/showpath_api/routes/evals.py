"""Test the AI, and go live only when the test passes."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.db.session import get_session, set_company
from showpath_api.logging import get_logger
from showpath_api.models import EvalQuestion, EvalRun, Product
from showpath_api.schemas.evals import (
    ClaimedRun,
    LiveBody,
    QuestionBody,
    QuestionOut,
    RunOut,
    RunResult,
)
from showpath_api.security import (
    EVERYONE,
    KNOWLEDGE_WRITERS,
    MANAGERS,
    Db,
    Member,
    owned_product,
    require_internal_token,
    require_role,
)

router = APIRouter(prefix="/products/{product_id}", tags=["evals"])
worker = APIRouter(
    prefix="/internal/evals", tags=["internal"], dependencies=[Depends(require_internal_token)]
)
log = get_logger()

Reader = Annotated[Member, Depends(require_role(*EVERYONE))]
Writer = Annotated[Member, Depends(require_role(*KNOWLEDGE_WRITERS))]
Manager = Annotated[Member, Depends(require_role(*MANAGERS))]
Session = Annotated[AsyncSession, Depends(get_session)]

MIN_QUESTIONS = 5  # one lucky question must not be enough to go live
STUCK_AFTER = timedelta(minutes=30)


async def _questions(session: AsyncSession, product_id: uuid.UUID) -> list[QuestionOut]:
    rows = await session.scalars(
        select(EvalQuestion)
        .where(EvalQuestion.product_id == product_id)
        .order_by(EvalQuestion.created_at)
    )
    return [QuestionOut.model_validate(q, from_attributes=True) for q in rows]


async def _runs(session: AsyncSession, product_id: uuid.UUID) -> list[EvalRun]:
    rows = await session.scalars(
        select(EvalRun)
        .where(EvalRun.product_id == product_id)
        .order_by(EvalRun.created_at.desc())
        .limit(5)
    )
    return list(rows.all())


@router.get("/questions")
async def list_questions(product_id: uuid.UUID, member: Reader, session: Db) -> list[QuestionOut]:
    await owned_product(session, product_id, member)
    return await _questions(session, product_id)


@router.post("/questions", status_code=status.HTTP_201_CREATED)
async def add_question(
    product_id: uuid.UUID, body: QuestionBody, member: Writer, session: Db
) -> QuestionOut:
    product = await owned_product(session, product_id, member)
    row = EvalQuestion(
        id=uuid.uuid4(),
        company_id=product.company_id,
        product_id=product.id,
        **body.model_dump(),
    )
    session.add(row)
    out = QuestionOut(id=row.id, **body.model_dump())
    await session.commit()
    return out


@router.delete("/questions/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_question(
    product_id: uuid.UUID, question_id: uuid.UUID, member: Writer, session: Db
) -> None:
    await owned_product(session, product_id, member)
    row = await session.get(EvalQuestion, question_id)
    if row is None or row.product_id != product_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Question not found")
    await session.delete(row)
    await session.commit()


@router.get("/evals")
async def list_runs(product_id: uuid.UUID, member: Reader, session: Db) -> list[RunOut]:
    await owned_product(session, product_id, member)
    return [
        RunOut.model_validate(r, from_attributes=True) for r in await _runs(session, product_id)
    ]


@router.post("/evals", status_code=status.HTTP_202_ACCEPTED)
async def start_run(product_id: uuid.UUID, member: Writer, session: Db) -> None:
    """Queue a test. The test worker (pnpm run dev:evals) picks it up."""
    product = await owned_product(session, product_id, member)
    if len(await _questions(session, product_id)) < MIN_QUESTIONS:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Add at least {MIN_QUESTIONS} test questions first"
        )
    for run in await _runs(session, product_id):
        if run.status not in ("queued", "running"):
            continue
        if datetime.now(UTC) - run.created_at < STUCK_AFTER:
            raise HTTPException(status.HTTP_409_CONFLICT, "A test is already running")
        run.status, run.error = "failed", "The test did not finish. Run it again."
    session.add(EvalRun(company_id=product.company_id, product_id=product.id))
    await session.commit()


@router.put("/live", status_code=status.HTTP_204_NO_CONTENT)
async def set_live(product_id: uuid.UUID, body: LiveBody, member: Manager, session: Db) -> None:
    """Switching off is always allowed. Switching on needs a passed latest test."""
    product = await owned_product(session, product_id, member)
    if body.live:
        runs = await _runs(session, product_id)
        if not runs or runs[0].status != "done" or not runs[0].passed:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "The latest test must pass before you go live"
            )
    product.is_live = body.live
    await session.commit()
    log.info("product_live_changed", product_id=str(product_id), live=body.live)


@worker.post("/claim")
async def claim(session: Session) -> ClaimedRun | None:
    """The oldest waiting test. Row-Level Security: we look company by company."""
    products = (await session.execute(select(Product.id, Product.company_id, Product.name))).all()
    for product_id, company_id, name in products:
        await set_company(session, company_id)
        run = await session.scalar(
            select(EvalRun)
            .where(EvalRun.product_id == product_id, EvalRun.status == "queued")
            .order_by(EvalRun.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if run is not None:
            run.status = "running"
            claimed = ClaimedRun(
                run_id=run.id,
                product_id=product_id,
                product_name=name,
                questions=await _questions(session, product_id),
            )
            await session.commit()
            return claimed
    return None


@worker.post("/{run_id}/result", status_code=status.HTTP_204_NO_CONTENT)
async def result(run_id: uuid.UUID, body: RunResult, session: Session) -> None:
    product = await session.get(Product, body.product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    await set_company(session, product.company_id)
    run = await session.get(EvalRun, run_id)
    if run is None or run.product_id != product.id or run.status != "running":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Test not found")
    run.status, run.passed, run.error = body.status, body.passed, body.error
    run.scores = [s.model_dump() for s in body.scores]
    run.failures = list(body.failures)
    await session.commit()
