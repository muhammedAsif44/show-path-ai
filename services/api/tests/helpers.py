"""Small helpers shared by the tests."""

from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.config import Settings
from showpath_api.models import Company, Product
from showpath_api.schemas.invites import InviteCreate, InviteCreated
from showpath_api.services.invites import create_invite


async def make_product(session: AsyncSession, slug: str = "orvynpms", live: bool = True) -> Product:
    company = Company(name="Orvyn Labs")
    session.add(company)
    await session.flush()
    product = Product(
        company_id=company.id, is_live=live, name="Orvyn PMS", slug=slug, domains=["localhost:3000"]
    )
    session.add(product)
    await session.commit()
    return product


async def make_invite(
    session: AsyncSession,
    *,
    slug: str = "orvynpms",
    role: str | None = "accountant",
    language: str | None = "en",
    days: int | None = None,
) -> InviteCreated:
    data = InviteCreate.model_validate(
        {
            "product_slug": slug,
            "customer_name": "Ravi Kumar",
            "customer_email": "ravi@example.com",
            "role": role,
            "language": language,
            "expires_in_days": days,
        }
    )
    return await create_invite(session, Settings(), data)
