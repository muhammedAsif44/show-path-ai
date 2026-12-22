"""Numbers for the Insights pages. Plain SQL and counting: no AI is used here.

Every function reads one product and a date range [start, end] (both days included, UTC).
The small pure functions (hours_saved, confusion_rows, weeks_between) are tested with sample data.
"""

import uuid
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from showpath_api.config import Settings
from showpath_api.insights.costs import meeting_cost
from showpath_api.insights.grouping import representative
from showpath_api.models import (
    Company,
    CustomerProgress,
    GuideEvent,
    Handoff,
    InsightQuestion,
    InsightRun,
    Meeting,
    PageCard,
    Plan,
    PlanItem,
    QuestionGroup,
    Role,
    StepAlert,
    Workflow,
    WorkflowStep,
)
from showpath_api.schemas.insights import (
    ConfusingPage,
    DayCount,
    KnowledgeGap,
    OutdatedStep,
    Overview,
    QuestionTopic,
    RoleProgress,
    TopQuestions,
    WeekCount,
)

WRONG_KINDS = ("wrong_click", "wrong_page")
TOP_LIMIT = 20


def bounds(start: date, end: date) -> tuple[datetime, datetime]:
    """[start 00:00, day after end 00:00) in UTC."""
    return (
        datetime.combine(start, time.min, UTC),
        datetime.combine(end + timedelta(days=1), time.min, UTC),
    )


def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def weeks_between(start: date, end: date) -> list[date]:
    weeks, current = [], monday(start)
    while current <= end:
        weeks.append(current)
        current += timedelta(days=7)
    return weeks


def hours_saved(meetings: Iterable[tuple[float | None, bool, bool]], human_hours: float) -> float:
    """Estimated human hours the AI saved.

    Each item = (minutes the meeting took, finished at least one task, a person had to join).
    A meeting saves (human_hours - its own length) when it finished a task and no person was
    needed. Meetings that were cut short or needed a person save nothing (we do not guess).
    """
    saved = 0.0
    for minutes, finished_task, had_person in meetings:
        if minutes is None or not finished_task or had_person:
            continue
        saved += max(0.0, human_hours - minutes / 60)
    return round(saved, 1)


@dataclass(frozen=True)
class PageEvent:
    kind: str
    page_key: str


def confusion_rows(
    question_pages: Iterable[str | None], events: Iterable[PageEvent]
) -> list[tuple[str, int, int, int, int]]:
    """(page_key, questions, wrong_clicks, hints, score) per page, most confusing first.

    score = questions + 2 x wrong clicks + hints (a wrong click shows the customer was lost).
    """
    questions: Counter[str] = Counter(p for p in question_pages if p)
    wrong: Counter[str] = Counter()
    hints: Counter[str] = Counter()
    for event in events:
        if event.kind in WRONG_KINDS:
            wrong[event.page_key] += 1
        elif event.kind == "hint":
            hints[event.page_key] += 1
    rows = [
        (key, questions[key], wrong[key], hints[key], questions[key] + 2 * wrong[key] + hints[key])
        for key in set(questions) | set(wrong) | set(hints)
    ]
    return sorted(rows, key=lambda r: (-r[4], r[0]))


async def overview(
    session: AsyncSession,
    settings: Settings,
    company: Company,
    product_id: uuid.UUID,
    start: date,
    end: date,
) -> Overview:
    lo, hi = bounds(start, end)
    meetings = list(
        await session.scalars(
            select(Meeting).where(
                Meeting.product_id == product_id,
                Meeting.kind == "customer",
                Meeting.created_at >= lo,
                Meeting.created_at < hi,
            )
        )
    )
    ids = [m.id for m in meetings]
    kinds: Counter[str] = Counter()
    task_meetings: set[uuid.UUID] = set()
    if ids:
        for meeting_id, kind in await session.execute(
            select(GuideEvent.meeting_id, GuideEvent.kind).where(GuideEvent.meeting_id.in_(ids))
        ):
            kinds[kind] += 1
            if kind in ("workflow_done", "practice_done"):
                task_meetings.add(meeting_id)
    handoff_meetings: set[uuid.UUID] = set()
    handoffs = 0
    if ids:
        for (meeting_id,) in await session.execute(
            select(Handoff.meeting_id).where(Handoff.meeting_id.in_(ids))
        ):
            handoffs += 1
            handoff_meetings.add(meeting_id)

    ended = [m for m in meetings if m.status == "ended" and m.ended_at is not None]
    minutes = {m.id: (m.ended_at - m.created_at).total_seconds() / 60 for m in ended if m.ended_at}
    ratings = [m.rating for m in meetings if m.rating is not None]
    costs = [meeting_cost(m.usage, settings) for m in meetings]
    known = [c for c in costs if c is not None]

    per_day_meetings: Counter[date] = Counter(m.created_at.astimezone(UTC).date() for m in meetings)
    per_day_questions: Counter[date] = Counter()
    for (asked,) in await session.execute(
        select(InsightQuestion.asked_at).where(
            InsightQuestion.product_id == product_id,
            InsightQuestion.asked_at >= lo,
            InsightQuestion.asked_at < hi,
        )
    ):
        per_day_questions[asked.astimezone(UTC).date()] += 1
    days = [
        DayCount(
            day=start + timedelta(days=i),
            meetings=per_day_meetings[start + timedelta(days=i)],
            questions=per_day_questions[start + timedelta(days=i)],
        )
        for i in range((end - start).days + 1)
    ]
    return Overview(
        start=start,
        end=end,
        meetings=len(meetings),
        finished_meetings=len(ended),
        avg_minutes=round(sum(minutes.values()) / len(minutes), 1) if minutes else None,
        tasks_finished=kinds["workflow_done"],
        practice_finished=kinds["practice_done"],
        handoffs=handoffs,
        wrong_clicks=sum(kinds[k] for k in WRONG_KINDS),
        rating_avg=round(sum(ratings) / len(ratings), 2) if ratings else None,
        rating_count=len(ratings),
        human_hours_per_onboarding=company.human_onboarding_hours,
        hours_saved=hours_saved(
            ((minutes.get(m.id), m.id in task_meetings, m.id in handoff_meetings) for m in ended),
            company.human_onboarding_hours,
        ),
        cost_total=round(sum(known), 2) if known else None,
        cost_per_meeting=round(sum(known) / len(known), 4) if known else None,
        days=days,
    )


async def top_questions(
    session: AsyncSession, product_id: uuid.UUID, start: date, end: date
) -> TopQuestions:
    lo, hi = bounds(start, end)
    rows = (
        await session.execute(
            select(InsightQuestion, QuestionGroup.name)
            .join(QuestionGroup, QuestionGroup.id == InsightQuestion.group_id)
            .where(
                InsightQuestion.product_id == product_id,
                InsightQuestion.asked_at >= lo,
                InsightQuestion.asked_at < hi,
            )
        )
    ).all()
    by_group: dict[uuid.UUID, list[InsightQuestion]] = defaultdict(list)
    names: dict[uuid.UUID, str] = {}
    for question, name in rows:
        assert question.group_id is not None
        by_group[question.group_id].append(question)
        names[question.group_id] = name
    weeks = weeks_between(start, end)
    topics = []
    for group_id, items in by_group.items():
        per_week = Counter(monday(q.asked_at.astimezone(UTC).date()) for q in items)
        topics.append(
            QuestionTopic(
                id=group_id,
                name=names[group_id],
                count=len(items),
                unanswered=sum(1 for q in items if not q.answered),
                example=representative([q.question for q in items]),
                weeks=[WeekCount(week=w, count=per_week[w]) for w in weeks],
            )
        )
    topics.sort(key=lambda t: (-t.count, t.name))
    last = await session.scalar(
        select(func.max(InsightRun.ran_at)).where(
            InsightRun.product_id == product_id, InsightRun.kind == "daily"
        )
    )
    return TopQuestions(topics=topics[:TOP_LIMIT], last_refresh=last)


async def _step_pages(session: AsyncSession, product_id: uuid.UUID) -> dict[tuple[str, str], str]:
    """(workflow key, step key) -> page key, so a wrong click can be tied to a page."""
    rows = await session.execute(
        select(Workflow.key, WorkflowStep.key, PageCard.key)
        .join(WorkflowStep, WorkflowStep.workflow_id == Workflow.id)
        .join(PageCard, PageCard.id == WorkflowStep.page_id)
        .where(Workflow.product_id == product_id)
    )
    return {(w, s): p for w, s, p in rows}


async def confusing_pages(
    session: AsyncSession, product_id: uuid.UUID, start: date, end: date
) -> list[ConfusingPage]:
    lo, hi = bounds(start, end)
    question_pages = list(
        await session.scalars(
            select(InsightQuestion.page_key).where(
                InsightQuestion.product_id == product_id,
                InsightQuestion.asked_at >= lo,
                InsightQuestion.asked_at < hi,
            )
        )
    )
    step_pages = await _step_pages(session, product_id)
    events = []
    for kind, workflow, step in await session.execute(
        select(GuideEvent.kind, GuideEvent.workflow, GuideEvent.step_id).where(
            GuideEvent.product_id == product_id,
            GuideEvent.created_at >= lo,
            GuideEvent.created_at < hi,
            GuideEvent.kind.in_((*WRONG_KINDS, "hint")),
        )
    ):
        page = step_pages.get((workflow or "", step or ""))
        if page:
            events.append(PageEvent(kind, page))
    cards = {
        c.key: c
        for c in await session.scalars(select(PageCard).where(PageCard.product_id == product_id))
    }
    result = []
    for key, questions, wrong, hints, score in confusion_rows(question_pages, events)[:TOP_LIMIT]:
        card = cards.get(key)
        result.append(
            ConfusingPage(
                page_key=key,
                title=card.title if card else key,
                page_id=card.id if card else None,
                questions=questions,
                wrong_clicks=wrong,
                hints=hints,
                score=score,
            )
        )
    return result


async def knowledge_gaps(
    session: AsyncSession, product_id: uuid.UUID, start: date, end: date
) -> list[KnowledgeGap]:
    lo, hi = bounds(start, end)
    rows = (
        await session.execute(
            select(InsightQuestion, QuestionGroup.name)
            .join(QuestionGroup, QuestionGroup.id == InsightQuestion.gap_group_id)
            .where(
                InsightQuestion.product_id == product_id,
                InsightQuestion.answered.is_(False),
                InsightQuestion.asked_at >= lo,
                InsightQuestion.asked_at < hi,
            )
        )
    ).all()
    grouped: dict[uuid.UUID, list[InsightQuestion]] = defaultdict(list)
    names: dict[uuid.UUID, str] = {}
    for question, name in rows:
        assert question.gap_group_id is not None
        grouped[question.gap_group_id].append(question)
        names[question.gap_group_id] = name
    gaps = []
    for group_id, items in grouped.items():
        distinct = list(dict.fromkeys(q.question for q in items))
        gaps.append(
            KnowledgeGap(
                id=group_id,
                name=names[group_id],
                count=len(items),
                examples=distinct[:3],
                last_seen=max(q.asked_at for q in items),
            )
        )
    gaps.sort(key=lambda g: (-g.count, g.name))
    return gaps[:TOP_LIMIT]


async def outdated_steps(session: AsyncSession, product_id: uuid.UUID) -> list[OutdatedStep]:
    """Steps the agent could not follow (button renamed or gone), not fixed yet. Newest first."""
    alerts = list(
        await session.scalars(
            select(StepAlert)
            .where(StepAlert.product_id == product_id, StepAlert.resolved_at.is_(None))
            .order_by(StepAlert.created_at.desc())
        )
    )
    by_step: dict[tuple[uuid.UUID, str], list[StepAlert]] = defaultdict(list)
    for alert in alerts:
        by_step[(alert.workflow_id, alert.step_id)].append(alert)
    workflows = {
        w.id: w
        for w in await session.scalars(select(Workflow).where(Workflow.product_id == product_id))
    }
    steps = {
        (s.workflow_id, s.key): s
        for s in await session.scalars(
            select(WorkflowStep).where(WorkflowStep.product_id == product_id)
        )
    }
    cards = {
        c.id: c
        for c in await session.scalars(select(PageCard).where(PageCard.product_id == product_id))
    }
    result = []
    for (workflow_id, step_key), items in by_step.items():
        workflow = workflows.get(workflow_id)
        if workflow is None:
            continue
        step = steps.get((workflow_id, step_key))
        card = cards.get(step.page_id) if step and step.page_id else None
        newest = items[0]
        result.append(
            OutdatedStep(
                alert_id=newest.id,
                workflow_id=workflow_id,
                workflow_name=workflow.name,
                step_number=step.step_order if step else None,
                step_text=str(step.target.get("text", "")) if step else "",
                reason=newest.reason,
                times=len(items),
                last_seen=newest.created_at,
                page_id=card.id if card else None,
                page_title=card.title if card else None,
                has_screenshot=bool(card and card.screenshot_key),
            )
        )
    result.sort(key=lambda r: r.last_seen, reverse=True)
    return result


async def plan_progress(session: AsyncSession, product_id: uuid.UUID) -> list[RoleProgress]:
    """Per role: how far its customers are in the learning plan (right now, not date filtered)."""
    result = []
    roles = await session.scalars(
        select(Role).where(Role.product_id == product_id).order_by(Role.name)
    )
    for role in roles:
        plan = await session.scalar(select(Plan).where(Plan.role_id == role.id))
        if plan is None:
            continue
        tasks = await session.scalar(
            select(func.count()).select_from(PlanItem).where(PlanItem.plan_id == plan.id)
        )
        rows = (
            await session.execute(
                select(CustomerProgress.customer_id, CustomerProgress.state)
                .join(PlanItem, PlanItem.id == CustomerProgress.plan_item_id)
                .where(PlanItem.plan_id == plan.id)
            )
        ).all()
        customers = len({c for c, _ in rows})
        done = sum(1 for _, s in rows if s == "done")
        taught = sum(1 for _, s in rows if s == "taught")
        slots = customers * (tasks or 0)
        result.append(
            RoleProgress(
                role=role.name,
                customers=customers,
                tasks=tasks or 0,
                done=done,
                taught=taught,
                percent_done=round(100 * done / slots) if slots else 0,
            )
        )
    return result
