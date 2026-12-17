"""Turn an approved staff answer into searchable knowledge (a chunk of kind "answer").

The text is "Question: ...\\nAnswer: ...", embedded with the same local model as every other
chunk, so the AI's normal knowledge search finds it. Blurred again before saving.
"""

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.knowledge.embeddings import EmbeddingProvider
from showpath_api.models import Chunk, KnowledgeSuggestion
from showpath_api.teach.grouping import redact


def answer_text(question: str, answer: str) -> str:
    return f"Question: {redact(question).strip()}\nAnswer: {redact(answer).strip()}"


async def add_answer(
    session: AsyncSession, embedder: EmbeddingProvider, suggestion: KnowledgeSuggestion
) -> Chunk:
    if suggestion.chunk_id is not None:  # approving twice replaces the old chunk
        await session.execute(delete(Chunk).where(Chunk.id == suggestion.chunk_id))
    text = answer_text(suggestion.question, suggestion.answer)
    [vector] = await embedder.embed_documents([text])
    chunk = Chunk(
        company_id=suggestion.company_id,
        product_id=suggestion.product_id,
        kind="answer",
        heading=redact(suggestion.question).strip()[:200],
        text=text,
        embedding=vector,
        model_id=embedder.model_id,
    )
    session.add(chunk)
    await session.flush()
    suggestion.chunk_id = chunk.id
    return chunk


async def remove_answer(session: AsyncSession, suggestion: KnowledgeSuggestion) -> None:
    if suggestion.chunk_id is not None:
        await session.execute(delete(Chunk).where(Chunk.id == suggestion.chunk_id))
        suggestion.chunk_id = None
