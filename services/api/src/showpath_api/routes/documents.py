"""Product documents: upload, list, re-process, delete.

Signed-in staff (by role), or scripts with X-Admin-Key.
"""

import re
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.config import Settings, get_settings
from showpath_api.db.session import get_session, set_company
from showpath_api.jobs import JobQueue, get_job_queue
from showpath_api.knowledge.parsing import SUPPORTED, extension_of
from showpath_api.knowledge.storage import Storage, get_storage
from showpath_api.logging import get_logger
from showpath_api.models import Chunk, Document
from showpath_api.schemas.documents import DocumentOut
from showpath_api.security import (
    EVERYONE,
    KNOWLEDGE_WRITERS,
    Member,
    owned_product,
    require_role_or_staff_key,
)

router = APIRouter(prefix="/products/{product_id}/documents", tags=["documents"])
log = get_logger()

Session = Annotated[AsyncSession, Depends(get_session)]
Config = Annotated[Settings, Depends(get_settings)]
Files = Annotated[Storage, Depends(get_storage)]
Queue = Annotated[JobQueue, Depends(get_job_queue)]
Reader = Annotated[Member, Depends(require_role_or_staff_key(*EVERYONE))]
Writer = Annotated[Member, Depends(require_role_or_staff_key(*KNOWLEDGE_WRITERS))]

CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".html": "text/html",
    ".htm": "text/html",
    ".md": "text/markdown",
    ".markdown": "text/markdown",
}


def safe_filename(name: str | None) -> str:
    """Only the last part of the name, printable characters, at most 200 long."""
    base = re.split(r"[\\/]", name or "")[-1]
    base = re.sub(r"[^\w .()-]", "_", base).strip(" .")
    return base[:200] or "document"


async def _out(session: AsyncSession, document: Document) -> DocumentOut:
    chunks = await session.scalar(
        select(func.count()).select_from(Chunk).where(Chunk.document_id == document.id)
    )
    return DocumentOut.model_validate(
        {
            "id": document.id,
            "product_id": document.product_id,
            "filename": document.filename,
            "status": document.status,
            "error": document.error,
            "size_bytes": document.size_bytes,
            "chunks": int(chunks or 0),
            "created_at": document.created_at,
            "updated_at": document.updated_at,
        }
    )


@router.post("", status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    product_id: uuid.UUID,
    file: UploadFile,
    session: Session,
    settings: Config,
    storage: Files,
    queue: Queue,
    member: Writer,
) -> DocumentOut:
    """Save the file and start processing it in the background. Check the status with GET."""
    filename = safe_filename(file.filename)
    ext = extension_of(filename)
    if ext not in SUPPORTED:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            "Upload a PDF, Word (.docx), HTML or Markdown file",
        )
    limit = settings.upload_max_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE,
            f"The file is bigger than {settings.upload_max_mb} MB",
        )
    if not data:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The file is empty")

    product = await owned_product(session, product_id, member)
    document_id = uuid.uuid4()
    # The storage key never contains the uploaded name, only ids.
    file_key = f"{product.company_id}/{product.id}/documents/{document_id}{ext}"
    await storage.put(file_key, data, CONTENT_TYPES[ext])

    await set_company(session, product.company_id)
    document = Document(
        id=document_id,
        company_id=product.company_id,
        product_id=product.id,
        filename=filename,
        file_key=file_key,
        content_type=CONTENT_TYPES[ext],
        size_bytes=len(data),
        status="uploaded",
    )
    session.add(document)
    await session.commit()
    await queue.enqueue_ingest(document_id, product.company_id)
    log.info(
        "document uploaded",
        extra={"document_id": str(document_id), "company_id": str(product.company_id)},
    )

    await set_company(session, product.company_id)
    await session.refresh(document)
    return await _out(session, document)


async def _document(
    session: AsyncSession, product_id: uuid.UUID, document_id: uuid.UUID, member: Member
) -> Document:
    product = await owned_product(session, product_id, member)
    document = await session.get(Document, document_id)
    if document is None or document.product_id != product.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    return document


@router.get("")
async def list_documents(
    product_id: uuid.UUID, session: Session, member: Reader
) -> list[DocumentOut]:
    await owned_product(session, product_id, member)
    documents = await session.scalars(
        select(Document)
        .where(Document.product_id == product_id)
        .order_by(Document.created_at.desc())
    )
    return [await _out(session, d) for d in documents.all()]


@router.get("/{document_id}")
async def read_document(
    product_id: uuid.UUID, document_id: uuid.UUID, session: Session, member: Reader
) -> DocumentOut:
    return await _out(session, await _document(session, product_id, document_id, member))


@router.post("/{document_id}/reprocess", status_code=status.HTTP_202_ACCEPTED)
async def reprocess_document(
    product_id: uuid.UUID,
    document_id: uuid.UUID,
    session: Session,
    queue: Queue,
    member: Writer,
) -> DocumentOut:
    document = await _document(session, product_id, document_id, member)
    document.status, document.error = "uploaded", None
    company_id = document.company_id
    await session.commit()
    await queue.enqueue_ingest(document_id, company_id)
    await set_company(session, company_id)
    await session.refresh(document)
    return await _out(session, document)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    product_id: uuid.UUID,
    document_id: uuid.UUID,
    session: Session,
    storage: Files,
    member: Writer,
) -> None:
    document = await _document(session, product_id, document_id, member)
    file_key = document.file_key
    await session.delete(document)  # its search pieces are deleted with it
    await session.commit()
    await storage.delete(file_key)
