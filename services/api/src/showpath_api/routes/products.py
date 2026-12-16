"""Products: create, edit, logo."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from showpath_api.knowledge.images import image_response, read_image
from showpath_api.knowledge.storage import Storage, get_storage
from showpath_api.models import Product
from showpath_api.schemas.admin import ProductBody, ProductOut
from showpath_api.security import EVERYONE, MANAGERS, Db, Member, owned_product, require_role
from showpath_api.services.progress import add_default_roles

router = APIRouter(prefix="/products", tags=["products"])

Reader = Annotated[Member, Depends(require_role(*EVERYONE))]
Manager = Annotated[Member, Depends(require_role(*MANAGERS))]
Files = Annotated[Storage, Depends(get_storage)]

SLUG_TAKEN = "That slug is already used. Pick another."


def _out(p: Product) -> ProductOut:
    return ProductOut(
        id=p.id,
        name=p.name,
        slug=p.slug,
        domains=p.domains,
        has_logo=bool(p.logo_url),
        is_live=p.is_live,
    )


@router.get("")
async def list_products(member: Reader, session: Db) -> list[ProductOut]:
    rows = await session.scalars(
        select(Product).where(Product.company_id == member.company_id).order_by(Product.name)
    )
    return [_out(p) for p in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_product(body: ProductBody, member: Manager, session: Db) -> ProductOut:
    assert member.company_id is not None
    product = Product(company_id=member.company_id, **body.model_dump())
    session.add(product)
    try:
        await session.flush()
        await add_default_roles(session, member.company_id, product.id)
        await session.commit()
    except IntegrityError:
        raise HTTPException(status.HTTP_409_CONFLICT, SLUG_TAKEN) from None
    return _out(product)


@router.put("/{product_id}")
async def update_product(
    product_id: uuid.UUID, body: ProductBody, member: Manager, session: Db
) -> ProductOut:
    product = await owned_product(session, product_id, member)
    product.name, product.slug, product.domains = body.name, body.slug, list(body.domains)
    try:
        await session.commit()
    except IntegrityError:
        raise HTTPException(status.HTTP_409_CONFLICT, SLUG_TAKEN) from None
    return _out(product)


@router.put("/{product_id}/logo")
async def upload_logo(
    product_id: uuid.UUID, file: UploadFile, member: Manager, session: Db, storage: Files
) -> ProductOut:
    product = await owned_product(session, product_id, member)
    data, ext, content_type = await read_image(file)
    product.logo_url = f"{product.company_id}/{product.id}/logo{ext}"  # storage key
    await storage.put(product.logo_url, data, content_type)
    await session.commit()
    return _out(product)


@router.get("/{product_id}/logo")
async def read_logo(product_id: uuid.UUID, member: Reader, session: Db, storage: Files) -> Response:
    product = await owned_product(session, product_id, member)
    return await image_response(storage, product.logo_url)
