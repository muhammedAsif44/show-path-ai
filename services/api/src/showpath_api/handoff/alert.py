"""The background job that tells the team a customer needs a person.

When the agent creates a handoff, the API saves the last lines of the conversation (blurred) in
handoff.summary and puts this job on the queue. The job:
1. asks the AI for a short summary (falls back to plain text if the AI fails),
2. finds OUR page card for the page the customer is on (title + screenshot),
3. sends the alert on every configured channel (email, Slack), and notes any channel errors.
"""

import uuid
from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from showpath_api.config import get_settings
from showpath_api.db.session import set_company
from showpath_api.handoff.channels import ChannelError, HandoffAlert, HandoffChannel
from showpath_api.handoff.summary import Asker, summarize
from showpath_api.knowledge.storage import Storage
from showpath_api.logging import get_logger
from showpath_api.models import Handoff, Meeting, Membership, PageCard, Product, User

log = get_logger()

REASONS = {
    "asked_for_person": "The customer asked for a person",
    "not_answered": "The AI could not answer two questions in a row",
    "frustrated": "The customer sounds frustrated",
    "sensitive_topic": "Billing, refund, cancellation or contract question",
    "ai_tool": "The AI decided a person should help",
    "staff_joined": "A team member joined to help",
}
ALERT_ROLES = ("owner", "admin", "support")


async def _recipients(session: AsyncSession, company_id: uuid.UUID) -> list[str]:
    fixed = get_settings().handoff_email.strip()
    if fixed:
        return [fixed]
    rows = await session.scalars(
        select(User.email)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.company_id == company_id, Membership.role.in_(ALERT_ROLES))
        .order_by(User.email)
    )
    return list(rows)


async def send_handoff_alert(
    sessions: async_sessionmaker[AsyncSession],
    storage: Storage,
    channels: list[HandoffChannel],
    get_asker: Callable[[], Asker],
    handoff_id: uuid.UUID,
    company_id: uuid.UUID,
) -> str:
    async with sessions() as session:
        await set_company(session, company_id)
        handoff = await session.get(Handoff, handoff_id)
        if handoff is None:
            return "no handoff"
        meeting = await session.get(Meeting, handoff.meeting_id)
        assert meeting is not None
        product = await session.get(Product, meeting.product_id)
        assert product is not None

        summary, by_ai = await summarize(handoff.summary, get_asker)
        handoff.summary = summary

        page_title, picture = None, None
        if handoff.page_key:
            page = await session.scalar(
                select(PageCard).where(
                    PageCard.product_id == product.id, PageCard.key == handoff.page_key
                )
            )
            if page is not None:
                page_title = page.title
                if page.screenshot_key:
                    try:
                        picture = await storage.get(page.screenshot_key) or None
                    except Exception:  # a missing picture never stops the alert
                        picture = None

        admin = get_settings().admin_base_url.rstrip("/")
        alert = HandoffAlert(
            product=product.name,
            customer=meeting.customer_name,
            reason=REASONS.get(handoff.reason, handoff.reason),
            summary=summary,
            last_question=handoff.last_question,
            page_title=page_title,
            page_picture=picture,
            join_url=f"{admin}/p/{product.id}/live",
            recipients=await _recipients(session, company_id),
        )
        errors: list[str] = []
        for channel in channels:
            try:
                await channel.send(alert)
            except ChannelError as error:
                errors.append(f"{channel.name}: {error}")
        handoff.alert_error = "; ".join(errors) if channels else "no alert channel is set"
        await session.commit()
        log.info(
            "handoff_alert",
            meeting_id=str(meeting.id),
            company_id=str(company_id),
            ai_summary=by_ai,
            failed=len(errors),
        )
        return "sent" if not errors else "partly sent"
