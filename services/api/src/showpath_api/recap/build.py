"""Build and send the recap after a meeting. Runs in the background worker (jobs.py).

What goes in (all from OUR data, never from the customer's screen):
- tasks finished in the meeting: from the meeting's guide events (workflow_done, practice_done),
  with the task's steps and the admin's page-card screenshots
- the questions the customer asked and short answers (blurred again here)
- learning plan progress and the next tasks
- a link to book the next session (if the company set booking hours)
"""

import uuid
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from showpath_api.config import get_settings
from showpath_api.db.session import set_company
from showpath_api.knowledge.storage import Storage
from showpath_api.logging import get_logger
from showpath_api.mailer.provider import Attachment, Email, EmailError, EmailProvider
from showpath_api.mailer.templates import Recap, RecapStep, RecapTask, recap_html, recap_text
from showpath_api.models import (
    Availability,
    GuideEvent,
    Meeting,
    MeetingRecap,
    PageCard,
    Product,
    Workflow,
    WorkflowStep,
)
from showpath_api.recap.pdf import recap_pdf
from showpath_api.services import progress
from showpath_api.teach.grouping import redact

log = get_logger()

MAX_TASKS = 6
MAX_PICTURES = 6
MAX_QUESTIONS = 10
DONE_KINDS = ("workflow_done", "practice_done")


def short(text: str, limit: int) -> str:
    text = " ".join(redact(text).split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


async def _tasks(
    session: AsyncSession, meeting: Meeting, storage: Storage
) -> tuple[list[RecapTask], dict[str, bytes]]:
    events = (
        await session.execute(
            select(GuideEvent.kind, GuideEvent.workflow)
            .where(GuideEvent.meeting_id == meeting.id, GuideEvent.kind.in_(DONE_KINDS))
            .order_by(GuideEvent.created_at)
        )
    ).all()
    states: dict[str, str] = {}
    for kind, key in events:
        if key:
            states[key] = "done" if kind == "practice_done" else states.get(key, "taught")
    tasks: list[RecapTask] = []
    pictures: dict[str, bytes] = {}
    shown_pages: set[uuid.UUID] = set()
    for key, state in list(states.items())[:MAX_TASKS]:
        workflow = await session.scalar(
            select(Workflow).where(Workflow.product_id == meeting.product_id, Workflow.key == key)
        )
        if workflow is None:
            continue
        rows = (
            await session.execute(
                select(WorkflowStep, PageCard)
                .outerjoin(PageCard, PageCard.id == WorkflowStep.page_id)
                .where(WorkflowStep.workflow_id == workflow.id)
                .order_by(WorkflowStep.step_order)
            )
        ).all()
        steps: list[RecapStep] = []
        for step, page in rows:
            text = str((step.narration or {}).get("en") or step.target.get("text") or "")
            picture_id = None
            # One picture per page, only the admin's own page-card screenshot.
            if (
                page is not None
                and page.screenshot_key
                and page.id not in shown_pages
                and len(pictures) < MAX_PICTURES
            ):
                try:
                    data = await storage.get(page.screenshot_key)
                except Exception:  # a missing picture never stops the recap
                    data = b""
                if data:
                    picture_id = f"page-{page.id.hex}@showpath"
                    pictures[picture_id] = data
                    shown_pages.add(page.id)
            steps.append(RecapStep(text=text, picture_id=picture_id))
        tasks.append(RecapTask(title=workflow.name, steps=steps, state=state))
    return tasks, pictures


async def build_recap(
    session: AsyncSession, meeting: Meeting, storage: Storage
) -> tuple[Recap, dict[str, bytes]]:
    product = await session.get(Product, meeting.product_id)
    assert product is not None
    availability = await session.get(Availability, meeting.product_id)
    zone = ZoneInfo(availability.timezone if availability else "UTC")
    recap = Recap(
        product=product.name,
        customer=meeting.customer_name,
        date=meeting.created_at.astimezone(zone).strftime("%d %b %Y"),
    )
    recap.tasks, pictures = await _tasks(session, meeting, storage)
    saved = await session.get(MeetingRecap, meeting.id)
    for pair in (saved.questions if saved else [])[:MAX_QUESTIONS]:
        question, answer = short(pair.get("question", ""), 200), short(pair.get("answer", ""), 400)
        if question:
            recap.questions.append((question, answer))
    plan = await progress.plan_for(session, meeting)
    recap.total = len(plan.items)
    recap.done = sum(1 for i in plan.items if i.state == "done")
    recap.next_topics = [i.title for i in plan.items if i.state != "done"][:3]
    if availability and any(availability.weekly.values()):
        recap.book_url = f"{get_settings().meet_base_url.rstrip('/')}/book/{product.slug}"
    return recap, pictures


async def send_recap(
    sessions: async_sessionmaker[AsyncSession],
    storage: Storage,
    mailer: EmailProvider,
    meeting_id: uuid.UUID,
    company_id: uuid.UUID,
) -> str:
    async with sessions() as session:
        await set_company(session, company_id)
        meeting = await session.get(Meeting, meeting_id)
        saved = await session.get(MeetingRecap, meeting_id)
        if meeting is None or saved is None:
            return "no meeting"
        if saved.sent_at is not None:
            return "already sent"  # the job may run twice; the email goes out once
        if meeting.kind == "teach":
            return "teach session: no recap"
        recap, pictures = await build_recap(session, meeting, storage)
        attachments = [
            Attachment(f"{pid}.{kind}", data, f"image/{kind}", inline_id=pid)
            for pid, data in pictures.items()
            for kind in ["png" if data.startswith(b"\x89PNG") else "jpeg"]
        ]
        attachments.append(
            Attachment("meeting-summary.pdf", recap_pdf(recap, pictures), "application/pdf")
        )
        email = Email(
            to=meeting.customer_email,
            subject=f"Your {recap.product} meeting summary",
            html=recap_html(recap),
            text=recap_text(recap),
            attachments=attachments,
        )
        try:
            await mailer.send(email)
        except EmailError as error:
            saved.error = f"Email not sent: {error}"
            await session.commit()
            raise
        saved.sent_at, saved.error = datetime.now(UTC), ""
        await session.commit()
        log.info("recap_sent", meeting_id=str(meeting_id), company_id=str(company_id))
        return "sent"
