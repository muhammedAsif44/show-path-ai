"""Hybrid search: meaning search (pgvector) + keyword search (Postgres full-text), merged.

- Meaning search: the question becomes numbers; we take the chunks whose numbers are closest
  (cosine distance). Finds "bill a customer" -> "Create an invoice" without shared words.
- Keyword search: Postgres full-text. Exact words like "GSTIN" or a button name win here.
- Merge: Reciprocal Rank Fusion (RRF). Each list gives 1 / (60 + rank) points; a chunk near the
  top of either list (or both) ends up first. Simple and needs no tuning of score scales.

The caller must have called set_company(): Row-Level Security hides other companies' rows.
"""

import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.knowledge.embeddings import EmbeddingProvider
from showpath_api.models import Chunk, Document, PageCard, Workflow

RRF_K = 60
CANDIDATES = 20


@dataclass
class SearchHit:
    chunk_id: uuid.UUID
    kind: str
    heading: str | None
    text: str
    score: float  # RRF score: higher is better
    similarity: float | None  # 0..1 meaning closeness, None if only found by keywords
    source: dict[str, Any] = field(default_factory=dict)


def reciprocal_rank_fusion(*rankings: list[uuid.UUID], k: int = RRF_K) -> dict[uuid.UUID, float]:
    scores: dict[uuid.UUID, float] = {}
    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
    return scores


async def _sources(session: AsyncSession, chunks: list[Chunk]) -> dict[uuid.UUID, dict[str, Any]]:
    doc_ids = {c.document_id for c in chunks if c.document_id}
    page_ids = {c.page_card_id for c in chunks if c.page_card_id}
    flow_ids = {c.workflow_id for c in chunks if c.workflow_id}
    docs = {
        d.id: d
        for d in (await session.scalars(select(Document).where(Document.id.in_(doc_ids)))).all()
    }
    pages = {
        p.id: p
        for p in (await session.scalars(select(PageCard).where(PageCard.id.in_(page_ids)))).all()
    }
    flows = {
        w.id: w
        for w in (await session.scalars(select(Workflow).where(Workflow.id.in_(flow_ids)))).all()
    }
    out: dict[uuid.UUID, dict[str, Any]] = {}
    for c in chunks:
        if c.document_id and c.document_id in docs:
            out[c.id] = {
                "type": "document",
                "document_id": str(c.document_id),
                "filename": docs[c.document_id].filename,
                "position": c.position,
            }
        elif c.page_card_id and c.page_card_id in pages:
            page = pages[c.page_card_id]
            out[c.id] = {"type": "page_card", "key": page.key, "title": page.title}
        elif c.workflow_id and c.workflow_id in flows:
            flow = flows[c.workflow_id]
            out[c.id] = {"type": "workflow", "key": flow.key, "name": flow.name}
    return out


async def search(
    session: AsyncSession,
    embedder: EmbeddingProvider,
    product_id: uuid.UUID,
    question: str,
    limit: int = 5,
) -> list[SearchHit]:
    question = question.strip()
    if not question:
        return []

    query_vector = await embedder.embed_query(question)
    distance = Chunk.embedding.cosine_distance(query_vector)
    by_meaning = (
        await session.execute(
            select(Chunk.id, distance.label("distance"))
            .where(Chunk.product_id == product_id)
            .order_by(distance)
            .limit(CANDIDATES)
        )
    ).all()

    tsquery = func.websearch_to_tsquery("english", question)
    rank = func.ts_rank_cd(Chunk.text_search, tsquery)
    by_keyword = (
        (
            await session.execute(
                select(Chunk.id)
                .where(Chunk.product_id == product_id, Chunk.text_search.op("@@")(tsquery))
                .order_by(rank.desc())
                .limit(CANDIDATES)
            )
        )
        .scalars()
        .all()
    )

    similarity = {row.id: 1.0 - float(row.distance) for row in by_meaning}
    scores = reciprocal_rank_fusion([row.id for row in by_meaning], list(by_keyword))
    best = sorted(scores, key=lambda cid: scores[cid], reverse=True)[:limit]
    if not best:
        return []

    chunks = {
        c.id: c for c in (await session.scalars(select(Chunk).where(Chunk.id.in_(best)))).all()
    }
    sources = await _sources(session, list(chunks.values()))
    return [
        SearchHit(
            chunk_id=cid,
            kind=chunks[cid].kind,
            heading=chunks[cid].heading,
            text=chunks[cid].text,
            score=round(scores[cid], 6),
            similarity=round(similarity[cid], 4) if cid in similarity else None,
            source=sources.get(cid, {}),
        )
        for cid in best
        if cid in chunks
    ]
