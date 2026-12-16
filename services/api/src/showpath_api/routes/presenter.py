"""Presenter settings of a product. No row yet = the defaults."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.models import PresenterSettings
from showpath_api.schemas.admin import PresenterBody
from showpath_api.security import EVERYONE, MANAGERS, Db, Member, owned_product, require_role

router = APIRouter(prefix="/products/{product_id}/presenter", tags=["presenter"])

Reader = Annotated[Member, Depends(require_role(*EVERYONE))]
Manager = Annotated[Member, Depends(require_role(*MANAGERS))]


async def presenter_for(session: AsyncSession, product_id: uuid.UUID) -> PresenterBody:
    """Call set_company (owned_product does) before this: the table has Row-Level Security."""
    row = await session.get(PresenterSettings, product_id)
    if row is None:
        return PresenterBody()
    return PresenterBody.model_validate(
        {name: getattr(row, name) for name in PresenterBody.model_fields}
    )


@router.get("")
async def read_presenter(product_id: uuid.UUID, member: Reader, session: Db) -> PresenterBody:
    await owned_product(session, product_id, member)
    return await presenter_for(session, product_id)


@router.put("")
async def save_presenter(
    product_id: uuid.UUID, body: PresenterBody, member: Manager, session: Db
) -> PresenterBody:
    product = await owned_product(session, product_id, member)
    row = await session.get(PresenterSettings, product.id) or PresenterSettings(
        product_id=product.id, company_id=product.company_id
    )
    for name, value in body.model_dump().items():
        setattr(row, name, value)
    session.add(row)
    await session.commit()
    return body
