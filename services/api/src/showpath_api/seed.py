"""Creates demo data: one company and the Orvyn PMS product.

Run with:  uv run python -m showpath_api.seed     (or: pnpm run db:seed)
Safe to run many times: it only creates what is missing.
"""

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.config import get_settings
from showpath_api.db.session import get_engine, get_sessionmaker
from showpath_api.models import Company, Product

DEMO_COMPANY_NAME = "Demo Company"
PRODUCT_SLUG = "orvynpms"


async def seed(session: AsyncSession, domain: str) -> Product:
    company = await session.scalar(select(Company).where(Company.name == DEMO_COMPANY_NAME))
    if company is None:
        company = Company(name=DEMO_COMPANY_NAME)
        session.add(company)
        await session.flush()

    product = await session.scalar(select(Product).where(Product.slug == PRODUCT_SLUG))
    if product is None:
        product = Product(
            company_id=company.id,
            name="Orvyn PMS",
            slug=PRODUCT_SLUG,
            is_live=True,
            domains=[domain],
        )
        session.add(product)
    elif domain not in product.domains:
        product.domains = [*product.domains, domain]

    await session.commit()
    return product


async def main() -> None:
    domain = get_settings().seed_product_domain
    async with get_sessionmaker()() as session:
        product = await seed(session, domain)
    await get_engine().dispose()
    print(f"Seeded product '{product.slug}' (id {product.id}) with domains {product.domains}")


if __name__ == "__main__":
    asyncio.run(main())
