"""The background job's work: file -> sections -> chunks -> embeddings -> saved chunks.

Status goes uploaded -> processing -> ready (or failed, with a plain reason).
"""

import logging
import uuid

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from showpath_api.db.session import set_company
from showpath_api.knowledge.chunking import chunk_sections
from showpath_api.knowledge.embeddings import EmbeddingProvider
from showpath_api.knowledge.parsing import ParseError, parse
from showpath_api.knowledge.storage import Storage
from showpath_api.models import Chunk, Document

log = logging.getLogger("showpath_api")

GENERIC_FAILURE = "Processing failed. Please upload the file again."


async def _set_status(
    sessions: async_sessionmaker[AsyncSession],
    company_id: uuid.UUID,
    document_id: uuid.UUID,
    status: str,
    error: str | None = None,
) -> None:
    async with sessions() as session:
        await set_company(session, company_id)
        document = await session.get(Document, document_id)
        if document is not None:
            document.status = status
            document.error = error
            await session.commit()


async def ingest_document(
    sessions: async_sessionmaker[AsyncSession],
    storage: Storage,
    embedder: EmbeddingProvider,
    document_id: uuid.UUID,
    company_id: uuid.UUID,
) -> str:
    """Process one uploaded document. Returns the final status."""
    async with sessions() as session:
        await set_company(session, company_id)
        document = await session.get(Document, document_id)
        if document is None:
            log.warning("ingest: document not found", extra={"document_id": str(document_id)})
            return "missing"
        document.status, document.error = "processing", None
        filename, file_key, product_id = document.filename, document.file_key, document.product_id
        await session.commit()

    try:
        data = await storage.get(file_key)
        drafts = chunk_sections(parse(filename, data))
        vectors = await embedder.embed_documents(
            [f"{d.heading}\n{d.text}" if d.heading else d.text for d in drafts]
        )
    except ParseError as error:
        await _set_status(sessions, company_id, document_id, "failed", str(error))
        return "failed"
    except Exception:
        log.exception("ingest failed", extra={"document_id": str(document_id)})
        await _set_status(sessions, company_id, document_id, "failed", GENERIC_FAILURE)
        return "failed"

    async with sessions() as session:
        await set_company(session, company_id)
        # Re-processing replaces the old chunks instead of adding duplicates.
        await session.execute(delete(Chunk).where(Chunk.document_id == document_id))
        session.add_all(
            Chunk(
                company_id=company_id,
                product_id=product_id,
                kind="document",
                document_id=document_id,
                position=draft.position,
                heading=draft.heading,
                text=draft.text,
                embedding=vector,
                model_id=embedder.model_id,
            )
            for draft, vector in zip(drafts, vectors, strict=True)
        )
        document = await session.get(Document, document_id)
        if document is not None:
            document.status, document.error = "ready", None
        await session.commit()
    log.info(
        "document ready",
        extra={
            "document_id": str(document_id),
            "company_id": str(company_id),
            "chunks": len(drafts),
        },
    )
    return "ready"
