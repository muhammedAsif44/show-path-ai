"""The nightly job: group the customers' questions and give each group a name.

For every product with questions in the last N days:
1. embed every question (embedding = a list of numbers that carries the meaning),
2. group the similar ones (grouping.py): once for "topics" (all questions) and once for
   "gaps" (only the questions the AI could not answer),
3. name new groups with one AI call (naming.py); groups that kept most members keep their
   id and name,
4. write a note in insight_runs.
Counting and charts are plain SQL later (metrics.py), so they are always exact.
"""

import uuid
from collections import Counter
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from showpath_api.config import Settings
from showpath_api.db.session import set_company
from showpath_api.insights.grouping import group_vectors
from showpath_api.insights.naming import Asker, name_groups, reuse_name
from showpath_api.knowledge.embeddings import EmbeddingProvider
from showpath_api.logging import get_logger
from showpath_api.models import Company, InsightQuestion, InsightRun, Product, QuestionGroup

log = get_logger()


def majority(ids: Sequence[uuid.UUID | None], taken: set[uuid.UUID]) -> uuid.UUID | None:
    """The old group id that at least half of the members had, if no other group took it."""
    named = [i for i in ids if i is not None]
    if not named:
        return None
    old, count = Counter(named).most_common(1)[0]
    return old if count * 2 >= len(ids) and old not in taken else None


async def regroup(
    session: AsyncSession,
    product: Product,
    kind: str,
    questions: Sequence[InsightQuestion],
    vectors: Sequence[Sequence[float]],
    get_asker: Callable[[], Asker],
    similarity: float,
) -> int:
    """Group `questions`, write group_id (topic) or gap_group_id (gap). Returns group count."""
    field = "group_id" if kind == "topic" else "gap_group_id"
    existing = {
        g.id: g
        for g in await session.scalars(
            select(QuestionGroup).where(
                QuestionGroup.product_id == product.id, QuestionGroup.kind == kind
            )
        )
    }
    groups = group_vectors(vectors, similarity)
    taken: set[uuid.UUID] = set()
    old_ids: list[uuid.UUID | None] = []
    old_names: list[str | None] = []
    for members in groups:
        old_members = [getattr(questions[i], field) for i in members]
        old_id = majority(old_members, taken)
        if old_id is not None:
            taken.add(old_id)
        old_ids.append(old_id)
        old_names.append(
            reuse_name([existing[o].name if o in existing else None for o in old_members])
        )
    names = await name_groups(
        get_asker, [[questions[i].question for i in members] for members in groups], old_names
    )
    now = datetime.now(UTC)
    group_of: dict[uuid.UUID, list[int]] = {}
    for members, old_id, name in zip(groups, old_ids, names, strict=True):
        group = existing.get(old_id) if old_id else None
        if group is None:
            group = QuestionGroup(
                id=uuid.uuid4(),
                company_id=product.company_id,
                product_id=product.id,
                kind=kind,
                name=name,
            )
            session.add(group)
        group.name, group.updated_at = name, now
        group_of[group.id] = members
    await session.flush()  # the groups must exist before questions point at them
    for group_id, members in group_of.items():
        for i in members:
            setattr(questions[i], field, group_id)
    await session.flush()
    for group_id in existing:
        if group_id not in taken:
            await session.execute(delete(QuestionGroup).where(QuestionGroup.id == group_id))
    return len(groups)


async def refresh_product(
    session: AsyncSession,
    product: Product,
    embedder: EmbeddingProvider,
    get_asker: Callable[[], Asker],
    settings: Settings,
    now: datetime,
) -> int:
    """Regroup one product. Returns the number of questions looked at."""
    since = now - timedelta(days=settings.insights_window_days)
    questions = list(
        await session.scalars(
            select(InsightQuestion)
            .where(InsightQuestion.product_id == product.id, InsightQuestion.asked_at >= since)
            .order_by(InsightQuestion.asked_at, InsightQuestion.id)
        )
    )
    # Older questions leave the groups (the window moved on).
    await session.execute(
        delete(InsightQuestion).where(
            InsightQuestion.product_id == product.id, InsightQuestion.asked_at < since
        )
    )
    if questions:
        vectors = await embedder.embed_documents([q.question for q in questions])
        similarity = settings.insights_group_similarity
        await regroup(session, product, "topic", questions, vectors, get_asker, similarity)
        gap_idx = [i for i, q in enumerate(questions) if not q.answered]
        await regroup(
            session,
            product,
            "gap",
            [questions[i] for i in gap_idx],
            [vectors[i] for i in gap_idx],
            get_asker,
            similarity,
        )
    session.add(
        InsightRun(
            id=uuid.uuid4(),
            company_id=product.company_id,
            product_id=product.id,
            kind="daily",
            note=f"{len(questions)} questions",
        )
    )
    return len(questions)


async def run_daily(
    sessions: async_sessionmaker[AsyncSession],
    embedder: EmbeddingProvider,
    get_asker: Callable[[], Asker],
    settings: Settings,
    now: datetime,
) -> int:
    """Every company, every product. One product failing does not stop the others."""
    async with sessions() as session:
        company_ids = list(await session.scalars(select(Company.id)))
    total = 0
    for company_id in company_ids:
        async with sessions() as session:
            await set_company(session, company_id)
            product_ids = list(
                await session.scalars(select(Product.id).where(Product.company_id == company_id))
            )
        for product_id in product_ids:
            total += await refresh_one(
                sessions, company_id, product_id, embedder, get_asker, settings, now
            )
    return total


async def refresh_one(
    sessions: async_sessionmaker[AsyncSession],
    company_id: uuid.UUID,
    product_id: uuid.UUID,
    embedder: EmbeddingProvider,
    get_asker: Callable[[], Asker],
    settings: Settings,
    now: datetime,
) -> int:
    async with sessions() as session:
        await set_company(session, company_id)
        product = await session.get(Product, product_id)
        if product is None:
            return 0
        try:
            count = await refresh_product(session, product, embedder, get_asker, settings, now)
            await session.commit()
        except Exception as error:
            await session.rollback()
            log.warning(
                "insights refresh failed",
                extra={"company_id": str(company_id), "error": str(error)},
            )
            return 0
    log.info("insights refreshed", extra={"company_id": str(company_id), "questions": count})
    return count
