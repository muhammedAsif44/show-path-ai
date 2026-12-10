"""Proof that one company can NEVER read or write another company's knowledge rows.

Tests run as the same non-superuser role as the app (Postgres skips RLS for superusers).
"""

import uuid

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.db.session import set_company
from showpath_api.models import Company, PageCard, Product


async def two_companies(session: AsyncSession) -> tuple[Product, Product]:
    """Company A and company B, each with one product. (These tables are not under RLS yet.)"""
    products = []
    for name in ("A", "B"):
        company = Company(name=f"Company {name}")
        session.add(company)
        await session.flush()
        product = Product(
            company_id=company.id, name=f"Product {name}", slug=f"product-{name.lower()}"
        )
        session.add(product)
        products.append(product)
    await session.commit()
    return products[0], products[1]


def card(product: Product, key: str) -> PageCard:
    return PageCard(
        company_id=product.company_id,
        product_id=product.id,
        key=key,
        url_pattern=f"/{key}",
        title=key,
    )


async def count_cards(session: AsyncSession) -> int:
    return int(await session.scalar(select(func.count()).select_from(PageCard)) or 0)


async def test_the_app_does_not_run_as_a_superuser(session: AsyncSession) -> None:
    is_super = await session.scalar(
        text("SELECT rolsuper FROM pg_roles WHERE rolname = current_user")
    )
    assert await session.scalar(text("SELECT current_user")) == "showpath_app"
    assert is_super is False


async def test_each_company_sees_only_its_own_rows(session: AsyncSession) -> None:
    a, b = await two_companies(session)
    company_a, company_b = a.company_id, b.company_id  # rollback() expires objects, so keep the ids

    await set_company(session, company_a)
    session.add(card(a, "a-invoices"))
    await session.commit()

    await set_company(session, company_b)
    session.add(card(b, "b-invoices"))
    await session.commit()

    await set_company(session, company_a)
    assert [c.key for c in (await session.scalars(select(PageCard))).all()] == ["a-invoices"]
    await session.rollback()

    await set_company(session, company_b)
    assert [c.key for c in (await session.scalars(select(PageCard))).all()] == ["b-invoices"]
    await session.rollback()


async def test_no_company_set_means_no_rows(session: AsyncSession) -> None:
    a, _ = await two_companies(session)
    await set_company(session, a.company_id)
    session.add(card(a, "a-only"))
    await session.commit()
    assert await count_cards(session) == 0  # new transaction, no company set


async def test_a_company_cannot_write_rows_for_another_company(session: AsyncSession) -> None:
    a, b = await two_companies(session)
    await set_company(session, b.company_id)
    session.add(card(a, "sneaky"))  # B tries to add a row that belongs to A
    with pytest.raises(DBAPIError):
        await session.commit()
    await session.rollback()


async def test_a_company_cannot_change_or_delete_another_companys_rows(
    session: AsyncSession,
) -> None:
    a, b = await two_companies(session)
    await set_company(session, a.company_id)
    session.add(card(a, "a-card"))
    await session.commit()

    await set_company(session, b.company_id)
    updated = await session.execute(text("UPDATE page_cards SET title = 'hacked'"))
    deleted = await session.execute(text("DELETE FROM page_cards"))
    assert updated.rowcount == 0 and deleted.rowcount == 0  # type: ignore[attr-defined]
    await session.commit()

    await set_company(session, a.company_id)
    titles = (await session.scalars(select(PageCard.title))).all()
    assert titles == ["a-card"]
    await session.rollback()


async def test_unknown_company_sees_nothing(session: AsyncSession) -> None:
    a, _ = await two_companies(session)
    await set_company(session, a.company_id)
    session.add(card(a, "x"))
    await session.commit()
    await set_company(session, uuid.uuid4())
    assert await count_cards(session) == 0
    await session.rollback()
