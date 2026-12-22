"""The weekly summary email for company owners and admins (one email per product).

Sent by a cron job (Monday morning by default). A note in insight_runs stops a second email for
the same product within 6 days, so a worker restart never sends it twice. A quiet week (no
meetings and nothing to fix) sends nothing.
"""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from showpath_api.config import Settings
from showpath_api.db.session import set_company
from showpath_api.insights import metrics
from showpath_api.logging import get_logger
from showpath_api.mailer.provider import Email, EmailProvider
from showpath_api.mailer.templates import WeeklySummary, weekly_email
from showpath_api.models import Company, InsightRun, Membership, Product, User

log = get_logger()
RECIPIENT_ROLES = ("owner", "admin")
MIN_GAP = timedelta(days=6)


async def build_summary(
    session: AsyncSession, settings: Settings, company: Company, product: Product, now: datetime
) -> WeeklySummary | None:
    end = now.date() - timedelta(days=1)
    start = end - timedelta(days=6)
    data = await metrics.overview(session, settings, company, product.id, start, end)
    topics = (await metrics.top_questions(session, product.id, start, end)).topics
    pages = await metrics.confusing_pages(session, product.id, start, end)
    gaps = await metrics.knowledge_gaps(session, product.id, start, end)
    outdated = await metrics.outdated_steps(session, product.id)
    if not (data.meetings or gaps or outdated):
        return None
    rating = (
        f"{data.rating_avg:g} ({data.rating_count} ratings)"
        if data.rating_avg is not None
        else "no ratings yet"
    )
    admin = settings.admin_base_url.rstrip("/")
    return WeeklySummary(
        product=product.name,
        period=f"{start:%d %b} to {end:%d %b}",
        meetings=data.meetings,
        finished=data.finished_meetings,
        rating=rating,
        hours_saved=data.hours_saved,
        handoffs=data.handoffs,
        top_questions=[(t.name, t.count) for t in topics[:3]],
        confusing_page=pages[0].title if pages else "",
        gaps=len(gaps),
        outdated=len(outdated),
        url=f"{admin}/p/{product.id}/insights",
    )


async def send_weekly(
    sessions: async_sessionmaker[AsyncSession],
    provider: EmailProvider,
    settings: Settings,
    now: datetime,
) -> int:
    """Returns how many emails were sent."""
    async with sessions() as session:
        companies = list(await session.scalars(select(Company)))
    sent = 0
    for company in companies:
        async with sessions() as session:
            await set_company(session, company.id)
            product_ids = list(
                await session.scalars(select(Product.id).where(Product.company_id == company.id))
            )
        for product_id in product_ids:
            try:
                sent += await _send_one(sessions, provider, settings, company, product_id, now)
            except Exception as error:  # one broken product must not stop the rest
                log.warning("weekly summary failed", extra={"error": str(error)})
    return sent


async def _send_one(
    sessions: async_sessionmaker[AsyncSession],
    provider: EmailProvider,
    settings: Settings,
    company: Company,
    product_id: uuid.UUID,
    now: datetime,
) -> int:
    async with sessions() as session:
        await set_company(session, company.id)
        last = await session.scalar(
            select(func.max(InsightRun.ran_at)).where(
                InsightRun.product_id == product_id, InsightRun.kind == "weekly"
            )
        )
        if last is not None and now - last.astimezone(UTC) < MIN_GAP:
            return 0
        product = await session.get(Product, product_id)
        if product is None:
            return 0
        summary = await build_summary(session, settings, company, product, now)
        if summary is None:
            return 0
        emails = list(
            await session.scalars(
                select(User.email)
                .join(Membership, Membership.user_id == User.id)
                .where(Membership.company_id == company.id, Membership.role.in_(RECIPIENT_ROLES))
                .order_by(User.email)
            )
        )
        subject, html, text = weekly_email(summary)
        sent = 0
        for address in emails:
            try:
                await provider.send(Email(to=address, subject=subject, html=html, text=text))
                sent += 1
            except Exception as error:
                log.warning("weekly email not sent", extra={"error": str(error)})
        if sent:
            session.add(
                InsightRun(
                    id=uuid.uuid4(),
                    company_id=company.id,
                    product_id=product_id,
                    kind="weekly",
                    note=f"{sent} emails",
                )
            )
            await session.commit()
        return sent
