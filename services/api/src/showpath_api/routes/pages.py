"""Page cards: what Maya knows about each screen of the product."""

import re
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.knowledge.embeddings import EmbeddingProvider, get_embedding_provider
from showpath_api.knowledge.images import image_response, read_image
from showpath_api.knowledge.reindex import index_page
from showpath_api.knowledge.storage import Storage, get_storage
from showpath_api.models import PageCard
from showpath_api.schemas.admin import PageBody, PageOut
from showpath_api.security import (
    EVERYONE,
    KNOWLEDGE_WRITERS,
    Db,
    Member,
    owned_product,
    require_role,
)

router = APIRouter(prefix="/products/{product_id}/pages", tags=["pages"])

Reader = Annotated[Member, Depends(require_role(*EVERYONE))]
Writer = Annotated[Member, Depends(require_role(*KNOWLEDGE_WRITERS))]
Embedder = Annotated[EmbeddingProvider, Depends(get_embedding_provider)]
Files = Annotated[Storage, Depends(get_storage)]


def make_key(name: str, taken: set[str]) -> str:
    """'Create invoice!' -> 'create-invoice' (with -2, -3 if already used)."""
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "item"
    key, n = base, 2
    while key in taken:
        key, n = f"{base}-{n}", n + 1
    return key


def _out(p: PageCard) -> PageOut:
    return PageOut.model_validate(
        {
            "id": p.id,
            "key": p.key,
            "title": p.title,
            "url_pattern": p.url_pattern,
            "headings": p.headings,
            "description": p.description,
            "elements": p.elements,
            "menu_path": p.menu_path,
            "has_screenshot": bool(p.screenshot_key),
        }
    )


async def _page(session: AsyncSession, product_id: uuid.UUID, page_id: uuid.UUID) -> PageCard:
    page = await session.get(PageCard, page_id)
    if page is None or page.product_id != product_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Page not found")
    return page


def _fill(page: PageCard, body: PageBody) -> None:
    page.title, page.url_pattern = body.title, body.url_pattern
    page.headings, page.description = list(body.headings), body.description
    page.menu_path = list(body.menu_path)
    page.elements = [e.model_dump(exclude_none=True) for e in body.elements]


@router.get("")
async def list_pages(product_id: uuid.UUID, member: Reader, session: Db) -> list[PageOut]:
    await owned_product(session, product_id, member)
    rows = await session.scalars(
        select(PageCard).where(PageCard.product_id == product_id).order_by(PageCard.title)
    )
    return [_out(p) for p in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_page(
    product_id: uuid.UUID, body: PageBody, member: Writer, session: Db, embedder: Embedder
) -> PageOut:
    product = await owned_product(session, product_id, member)
    taken = set(
        await session.scalars(select(PageCard.key).where(PageCard.product_id == product.id))
    )
    page = PageCard(
        id=uuid.uuid4(),
        company_id=product.company_id,
        product_id=product.id,
        key=make_key(body.title, taken),
    )
    _fill(page, body)
    session.add(page)
    await session.flush()
    await index_page(session, embedder, page)
    out = _out(page)
    await session.commit()
    return out


@router.put("/{page_id}")
async def update_page(
    product_id: uuid.UUID,
    page_id: uuid.UUID,
    body: PageBody,
    member: Writer,
    session: Db,
    embedder: Embedder,
) -> PageOut:
    await owned_product(session, product_id, member)
    page = await _page(session, product_id, page_id)
    _fill(page, body)
    await index_page(session, embedder, page)
    out = _out(page)
    await session.commit()
    return out


@router.delete("/{page_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_page(
    product_id: uuid.UUID, page_id: uuid.UUID, member: Writer, session: Db
) -> None:
    await owned_product(session, product_id, member)
    await session.delete(await _page(session, product_id, page_id))  # its search rows go too
    await session.commit()


@router.put("/{page_id}/screenshot")
async def upload_screenshot(
    product_id: uuid.UUID,
    page_id: uuid.UUID,
    file: UploadFile,
    member: Writer,
    session: Db,
    storage: Files,
) -> PageOut:
    product = await owned_product(session, product_id, member)
    page = await _page(session, product_id, page_id)
    data, ext, content_type = await read_image(file)
    page.screenshot_key = f"{product.company_id}/{product.id}/pages/{page.id}{ext}"
    await storage.put(page.screenshot_key, data, content_type)
    out = _out(page)
    await session.commit()
    return out


@router.get("/{page_id}/screenshot")
async def read_screenshot(
    product_id: uuid.UUID, page_id: uuid.UUID, member: Reader, session: Db, storage: Files
) -> Response:
    await owned_product(session, product_id, member)
    page = await _page(session, product_id, page_id)
    return await image_response(storage, page.screenshot_key)
