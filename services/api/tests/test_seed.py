from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.models import Company, Product
from showpath_api.seed import seed


async def test_seed_creates_demo_company_and_orvynpms(session: AsyncSession) -> None:
    product = await seed(session, "localhost:3000")
    assert product.slug == "orvynpms"
    assert product.name == "Orvyn PMS"
    assert product.domains == ["localhost:3000"]
    company = await session.get(Company, product.company_id)
    assert company is not None
    assert company.name == "Demo Company"


async def test_seed_twice_does_not_duplicate(session: AsyncSession) -> None:
    await seed(session, "localhost:3000")
    await seed(session, "localhost:3000")
    assert await session.scalar(select(func.count()).select_from(Company)) == 1
    assert await session.scalar(select(func.count()).select_from(Product)) == 1


async def test_seed_adds_a_new_configured_domain(session: AsyncSession) -> None:
    await seed(session, "localhost:3000")
    product = await seed(session, "staging.example.com")
    assert product.domains == ["localhost:3000", "staging.example.com"]
