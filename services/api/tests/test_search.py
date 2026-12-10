import uuid

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from showpath_api.db.session import set_company
from showpath_api.knowledge.embeddings import FakeEmbeddingProvider
from showpath_api.knowledge.search import reciprocal_rank_fusion, search
from tests.helpers import make_product
from tests.knowledge_helpers import add_document_chunks

TEXTS = [
    "Create an invoice: open Sales, click New Invoice, fill in the customer and click Save.",
    "Your GSTIN is the tax number of your business. Find it under Settings, Company.",
    "To delete your account, contact support.",
]


def test_rrf_rewards_items_high_in_both_lists() -> None:
    a, b, c = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    scores = reciprocal_rank_fusion([a, b, c], [b, c])
    assert max(scores, key=lambda k: scores[k]) == b
    assert scores[c] > scores[a]  # found by both searches beats first place in only one


async def run(
    sessions: async_sessionmaker[AsyncSession],
    product_id: uuid.UUID,
    company_id: uuid.UUID,
    question: str,
) -> list[str]:
    async with sessions() as s:
        await set_company(s, company_id)
        hits = await search(s, FakeEmbeddingProvider(), product_id, question, limit=3)
        return [h.text for h in hits]


async def test_keyword_search_finds_exact_terms(
    sessions: async_sessionmaker[AsyncSession], session: AsyncSession
) -> None:
    product = await make_product(session)
    await add_document_chunks(sessions, product, "help.md", TEXTS)
    results = await run(sessions, product.id, product.company_id, "GSTIN")
    assert results[0] == TEXTS[1]


async def test_search_returns_the_right_chunk_for_a_question(
    sessions: async_sessionmaker[AsyncSession], session: AsyncSession
) -> None:
    product = await make_product(session)
    await add_document_chunks(sessions, product, "help.md", TEXTS)
    results = await run(
        sessions, product.id, product.company_id, "how do I create an invoice for a customer"
    )
    assert results[0] == TEXTS[0]


async def test_results_have_text_source_and_score(
    sessions: async_sessionmaker[AsyncSession], session: AsyncSession
) -> None:
    product = await make_product(session)
    await add_document_chunks(sessions, product, "help.md", TEXTS)
    async with sessions() as s:
        await set_company(s, product.company_id)
        [hit, *_] = await search(
            s, FakeEmbeddingProvider(), product.id, "GSTIN tax number", limit=3
        )
    assert hit.source["type"] == "document" and hit.source["filename"] == "help.md"
    assert hit.score > 0 and hit.similarity is not None and 0 <= hit.similarity <= 1


async def test_only_this_products_knowledge_is_searched(
    sessions: async_sessionmaker[AsyncSession], session: AsyncSession
) -> None:
    product = await make_product(session)
    other = await make_product(session, slug="other")
    await add_document_chunks(
        sessions, other, "other.md", ["GSTIN appears only in the other product."]
    )
    assert await run(sessions, product.id, product.company_id, "GSTIN") == []


async def test_another_companys_knowledge_is_invisible_even_with_its_product_id(
    sessions: async_sessionmaker[AsyncSession], session: AsyncSession
) -> None:
    mine = await make_product(session)
    theirs = await make_product(session, slug="theirs")
    await add_document_chunks(sessions, theirs, "secret.md", ["Their secret GSTIN process."])
    # Ask for THEIR product while working as MY company: RLS returns nothing.
    assert await run(sessions, theirs.id, mine.company_id, "GSTIN") == []


async def test_empty_question_returns_nothing(
    sessions: async_sessionmaker[AsyncSession], session: AsyncSession
) -> None:
    product = await make_product(session)
    await add_document_chunks(sessions, product, "help.md", TEXTS)
    assert await run(sessions, product.id, product.company_id, "   ") == []
