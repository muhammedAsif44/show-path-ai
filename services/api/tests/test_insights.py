# ruff: noqa: E501
"""Insights: questions saved at the end of a meeting, nightly grouping, numbers, outdated steps,
weekly email, ratings. Sample data only (fake embeddings, fake AI, fake email)."""

from datetime import UTC, datetime, timedelta
from typing import TypeVar

from httpx import AsyncClient
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from showpath_api.config import Settings
from showpath_api.db.session import set_company
from showpath_api.insights.refresh import refresh_product, run_daily
from showpath_api.insights.weekly import send_weekly
from showpath_api.knowledge.embeddings import FakeEmbeddingProvider
from showpath_api.mailer.provider import MemoryEmail
from showpath_api.models import (
    GuideEvent,
    Handoff,
    InsightQuestion,
    PageCard,
    Product,
    QuestionGroup,
    StepAlert,
    Workflow,
    WorkflowStep,
)
from tests.conftest import INTERNAL_TOKEN, FakeQueue
from tests.helpers import make_product
from tests.test_auth import make_user, sign_in
from tests.test_handoffs import make_meeting

AGENT = {"Authorization": f"Bearer {INTERNAL_TOKEN}"}
SETTINGS = Settings(insights_group_similarity=0.6)


T = TypeVar("T", bound=BaseModel)


class Namer:
    """A fake AI that names every group "Topic <first question word list>"."""

    async def ask(self, system: str, text: str, output: type[T]) -> T:
        return output.model_validate(
            {"names": [f"Topic {i}" for i in range(text.count("<group>"))]}
        )


def namer() -> Namer:
    return Namer()


async def add_questions(
    session: AsyncSession, product: Product, rows: list[tuple[str, bool]], days_ago: int = 1
) -> None:
    await set_company(session, product.company_id)
    meeting = await make_meeting(session, product, status="ended")
    await set_company(session, product.company_id)
    for text, answered in rows:
        session.add(
            InsightQuestion(
                company_id=product.company_id,
                product_id=product.id,
                meeting_id=meeting.id,
                asked_at=datetime.now(UTC) - timedelta(days=days_ago),
                question=text,
                page_key="invoices",
                answered=answered,
            )
        )
    await session.commit()


GUEST = ["How do I add a new guest?", "How can I add a guest?", "Where do I add a new guest"]
INVOICE = ["How do I print an invoice?", "How can I print the invoice?"]


async def test_end_of_meeting_saves_blurred_questions_once(
    client: AsyncClient, session: AsyncSession, queue: FakeQueue
) -> None:
    product = await make_product(session)
    meeting = await make_meeting(session, product, status="live")
    body = {
        "product_id": str(product.id),
        "questions": [
            {
                "question": "Mail ravi@example.com about 9876543210?",
                "answer": "ok",
                "page": "bookings",
            },
            {"question": "How do I export to Tally?", "answer": "", "answered": False},
        ],
    }
    for _ in range(2):  # the agent may call "end" twice: no duplicates
        assert (
            await client.post(f"/internal/meetings/{meeting.id}/end", json=body, headers=AGENT)
        ).status_code == 202
    await set_company(session, product.company_id)
    rows = list(await session.scalars(select(InsightQuestion).order_by(InsightQuestion.question)))
    assert len(rows) == 2
    first = next(r for r in rows if "Mail" in r.question)
    assert "ravi@example.com" not in first.question and "9876543210" not in first.question
    assert first.page_key == "bookings" and first.answered
    assert next(r for r in rows if "Tally" in r.question).answered is False


async def test_rating_is_saved_and_checked(client: AsyncClient, session: AsyncSession) -> None:
    product = await make_product(session)
    meeting = await make_meeting(session, product, status="live")
    url = f"/internal/meetings/{meeting.id}/rating"
    ok = {"product_id": str(product.id), "stars": 4, "comment": "Great, call 9876543210"}
    assert (await client.post(url, json=ok, headers=AGENT)).status_code == 204
    for bad in (0, 6):
        assert (await client.post(url, json={**ok, "stars": bad}, headers=AGENT)).status_code == 422
    assert (await client.post(url, json=ok)).status_code == 401  # needs the service token
    await set_company(session, product.company_id)
    await session.refresh(meeting)
    assert meeting.rating == 4 and "9876543210" not in meeting.rating_comment


async def test_nightly_job_groups_names_and_keeps_group_ids(session: AsyncSession) -> None:
    product = await make_product(session)
    await add_questions(session, product, [(q, True) for q in GUEST + INVOICE])
    await add_questions(session, product, [("How do I export to Tally?", False)])
    embedder = FakeEmbeddingProvider()
    now = datetime.now(UTC)

    await set_company(session, product.company_id)
    count = await refresh_product(session, product, embedder, namer, SETTINGS, now)
    await session.commit()
    assert count == 6
    await set_company(session, product.company_id)  # a commit ends the company setting
    groups = list(await session.scalars(select(QuestionGroup).where(QuestionGroup.kind == "topic")))
    assert len(groups) == 3  # guests, invoices, tally
    gaps = list(await session.scalars(select(QuestionGroup).where(QuestionGroup.kind == "gap")))
    assert len(gaps) == 1
    members = list(await session.scalars(select(InsightQuestion.group_id)))
    sizes = sorted(members.count(g.id) for g in groups)
    assert sizes == [1, 2, 3]
    before = {g.id for g in groups}

    await set_company(session, product.company_id)
    await refresh_product(session, product, embedder, namer, SETTINGS, now)  # the next night
    await session.commit()
    await set_company(session, product.company_id)
    after = {
        g.id
        for g in await session.scalars(select(QuestionGroup).where(QuestionGroup.kind == "topic"))
    }
    assert after == before  # same questions: same groups (ids and names stay)


async def test_old_questions_leave_after_the_window(session: AsyncSession) -> None:
    product = await make_product(session)
    await add_questions(session, product, [("How do I add a new guest?", True)], days_ago=120)
    await add_questions(session, product, [("How can I add a guest?", True)], days_ago=2)
    await set_company(session, product.company_id)
    await refresh_product(
        session, product, FakeEmbeddingProvider(), namer, SETTINGS, datetime.now(UTC)
    )
    await session.commit()
    await set_company(session, product.company_id)
    texts = list(await session.scalars(select(InsightQuestion.question)))
    assert texts == ["How can I add a guest?"]


async def test_one_failing_product_does_not_stop_the_run(
    sessions: async_sessionmaker[AsyncSession], session: AsyncSession
) -> None:
    product = await make_product(session)
    await add_questions(session, product, [(q, True) for q in GUEST])

    class Broken:
        model_id = "broken"
        dim = 4

        async def embed_documents(self, texts: list[str]) -> list[list[float]]:
            raise RuntimeError("model missing")

        async def embed_query(self, text: str) -> list[float]:
            raise RuntimeError("model missing")

    # Must not raise: the failure is logged and the product is skipped.
    assert await run_daily(sessions, Broken(), namer, SETTINGS, datetime.now(UTC)) == 0
    await run_daily(sessions, FakeEmbeddingProvider(), namer, SETTINGS, datetime.now(UTC))
    await set_company(session, product.company_id)
    assert len(list(await session.scalars(select(QuestionGroup)))) == 1


async def _seed_numbers(session: AsyncSession, product: Product, days_ago: int = 0) -> None:
    """Three meetings: one finished a task (30 min), one with a person, one rated."""
    await set_company(session, product.company_id)
    now = datetime.now(UTC) - timedelta(days=days_ago)
    good = await make_meeting(session, product, status="ended")
    helped = await make_meeting(session, product, status="ended")
    await set_company(session, product.company_id)
    good.created_at, good.ended_at, good.rating = (
        now - timedelta(minutes=40),
        now - timedelta(minutes=10),
        5,
    )
    helped.created_at, helped.ended_at, helped.rating = (
        now - timedelta(hours=3),
        now - timedelta(hours=2),
        3,
    )
    session.add_all(
        [
            GuideEvent(company_id=product.company_id, product_id=product.id, meeting_id=good.id, kind="workflow_done", workflow="w", step_id="s1"),
            GuideEvent(company_id=product.company_id, product_id=product.id, meeting_id=good.id, kind="wrong_click", workflow="w", step_id="s1"),
            GuideEvent(company_id=product.company_id, product_id=product.id, meeting_id=helped.id, kind="workflow_done", workflow="w", step_id="s1"),
            Handoff(company_id=product.company_id, meeting_id=helped.id, reason="asked_for_person"),
        ]
    )  # fmt: skip
    await session.commit()


async def test_overview_numbers(client: AsyncClient, session: AsyncSession) -> None:
    product = await make_product(session)
    await _seed_numbers(session, product)
    await sign_in(client, session, product, "support")
    data = (await client.get(f"/products/{product.id}/insights/overview")).json()
    assert data["meetings"] == 2 and data["finished_meetings"] == 2
    assert data["tasks_finished"] == 2 and data["wrong_clicks"] == 1 and data["handoffs"] == 1
    assert data["rating_avg"] == 4.0 and data["rating_count"] == 2
    assert data["avg_minutes"] == 45.0  # (30 + 60) / 2
    assert data["hours_saved"] == 1.5  # default 2 h human - 0.5 h; the helped meeting saves nothing
    assert data["cost_total"] is None  # no prices set: cost is unknown, not 0
    assert len(data["days"]) == 30 and sum(d["meetings"] for d in data["days"]) == 2


async def test_human_hours_setting_changes_hours_saved(
    client: AsyncClient, session: AsyncSession
) -> None:
    product = await make_product(session)
    await _seed_numbers(session, product)
    await sign_in(client, session, product, "owner")
    put = await client.put("/company/settings", json={"human_onboarding_hours": 4})
    assert put.status_code == 200 and put.json()["human_onboarding_hours"] == 4
    assert put.json()["transcript_retention_days"] == 90  # the other setting stays
    data = (await client.get(f"/products/{product.id}/insights/overview")).json()
    assert data["hours_saved"] == 3.5


async def test_top_questions_have_weekly_counts_and_date_filter(
    client: AsyncClient, session: AsyncSession
) -> None:
    product = await make_product(session)
    await add_questions(session, product, [(q, True) for q in GUEST + INVOICE], days_ago=2)
    await set_company(session, product.company_id)
    await refresh_product(
        session, product, FakeEmbeddingProvider(), namer, SETTINGS, datetime.now(UTC)
    )
    await session.commit()
    await sign_in(client, session, product, "editor")
    topics = (await client.get(f"/products/{product.id}/insights/questions")).json()["topics"]
    assert [t["count"] for t in topics] == [3, 2]
    assert sum(w["count"] for w in topics[0]["weeks"]) == 3
    assert topics[0]["name"].startswith("Topic")
    day = (datetime.now(UTC) - timedelta(days=20)).date().isoformat()
    earlier = (datetime.now(UTC) - timedelta(days=10)).date().isoformat()
    old = await client.get(f"/products/{product.id}/insights/questions?start={day}&end={earlier}")
    assert old.json()["topics"] == []  # nothing was asked in that window
    bad = await client.get(f"/products/{product.id}/insights/questions?start={earlier}&end={day}")
    assert bad.status_code == 422


async def test_gaps_only_list_unanswered_questions(
    client: AsyncClient, session: AsyncSession
) -> None:
    product = await make_product(session)
    await add_questions(session, product, [(q, True) for q in GUEST])
    await add_questions(
        session,
        product,
        [("How do I export to Tally?", False), ("How can I export to Tally?", False)],
    )
    await set_company(session, product.company_id)
    await refresh_product(
        session, product, FakeEmbeddingProvider(), namer, SETTINGS, datetime.now(UTC)
    )
    await session.commit()
    await sign_in(client, session, product, "admin")
    gaps = (await client.get(f"/products/{product.id}/insights/gaps")).json()
    assert len(gaps) == 1 and gaps[0]["count"] == 2
    assert "Tally" in gaps[0]["examples"][0]


async def _workflow_with_step(session: AsyncSession, product: Product) -> tuple[Workflow, PageCard]:
    await set_company(session, product.company_id)
    page = PageCard(company_id=product.company_id, product_id=product.id, key="bookings", url_pattern="/bookings", title="Bookings", screenshot_key="p.jpg")  # fmt: skip
    workflow = Workflow(company_id=product.company_id, product_id=product.id, key="create-booking", name="Create a booking")  # fmt: skip
    session.add_all([page, workflow])
    await session.flush()
    session.add(
        WorkflowStep(
            company_id=product.company_id,
            product_id=product.id,
            workflow_id=workflow.id,
            step_order=2,
            key="s2",
            page_id=page.id,
            target={"text": "New Booking"},
            narration={"en": "Click it."},
        )  # fmt: skip
    )
    await session.commit()
    return workflow, page


async def test_confusing_pages_use_questions_wrong_clicks_and_hints(
    client: AsyncClient, session: AsyncSession
) -> None:
    product = await make_product(session)
    workflow, _ = await _workflow_with_step(session, product)
    meeting = await make_meeting(session, product, status="ended")
    await add_questions(session, product, [("How do I add a new guest?", True)])  # page "invoices"
    await set_company(session, product.company_id)
    for kind in ("wrong_click", "wrong_click", "hint"):
        session.add(GuideEvent(company_id=product.company_id, product_id=product.id, meeting_id=meeting.id, kind=kind, workflow="create-booking", step_id="s2"))  # fmt: skip
    await session.commit()
    await sign_in(client, session, product, "owner")
    pages = (await client.get(f"/products/{product.id}/insights/pages")).json()
    assert pages[0]["page_key"] == "bookings" and pages[0]["title"] == "Bookings"
    assert (pages[0]["wrong_clicks"], pages[0]["hints"], pages[0]["score"]) == (2, 1, 5)
    assert pages[1]["page_key"] == "invoices" and pages[1]["questions"] == 1
    assert workflow.key == "create-booking"


async def test_outdated_steps_show_page_and_can_be_marked_fixed(
    client: AsyncClient, session: AsyncSession
) -> None:
    product = await make_product(session)
    workflow, page = await _workflow_with_step(session, product)
    await set_company(session, product.company_id)
    ids = []
    for _ in range(2):  # the same step failed twice: one row, "times: 2"
        alert = StepAlert(company_id=product.company_id, product_id=product.id, workflow_id=workflow.id, step_id="s2", reason="Button 'New Booking' not found")  # fmt: skip
        session.add(alert)
        await session.flush()
        ids.append(alert.id)
    await session.commit()

    await sign_in(client, session, product, "support")
    rows = (await client.get(f"/products/{product.id}/insights/outdated")).json()
    assert len(rows) == 1 and rows[0]["times"] == 2
    assert rows[0]["workflow_name"] == "Create a booking" and rows[0]["step_number"] == 2
    assert rows[0]["step_text"] == "New Booking" and rows[0]["page_title"] == "Bookings"
    assert rows[0]["has_screenshot"] is True and rows[0]["page_id"] == str(page.id)
    resolve = f"/products/{product.id}/insights/outdated/{rows[0]['alert_id']}/resolve"
    assert (await client.post(resolve)).status_code == 403  # support cannot edit workflows

    await sign_in(client, session, product, "editor")
    assert (await client.post(resolve)).status_code == 204
    assert (await client.get(f"/products/{product.id}/insights/outdated")).json() == []


async def test_other_company_and_roles(
    client: AsyncClient, session: AsyncSession, queue: FakeQueue
) -> None:
    product = await make_product(session)
    other = await make_product(session, slug="other")
    await sign_in(client, session, other, "owner")
    for name in ("overview", "questions", "pages", "gaps", "outdated", "plans"):
        assert (await client.get(f"/products/{product.id}/insights/{name}")).status_code == 404
    await sign_in(client, session, product, "editor")
    assert (await client.post(f"/products/{product.id}/insights/refresh")).status_code == 403
    await sign_in(client, session, product, "admin")
    assert (await client.post(f"/products/{product.id}/insights/refresh")).status_code == 202
    assert queue.insights == [(product.id, product.company_id)]


async def test_weekly_email_goes_to_owners_and_admins_once(
    sessions: async_sessionmaker[AsyncSession], session: AsyncSession, mailbox: MemoryEmail
) -> None:
    product = await make_product(session)
    await _seed_numbers(session, product, days_ago=2)
    for role in ("owner", "admin", "support"):
        await make_user(session, product, role)
    now = datetime.now(UTC)
    assert await send_weekly(sessions, mailbox, Settings(), now) == 2  # owner + admin, not support
    assert {m.to.split("-")[0] for m in mailbox.sent} == {"owner", "admin"}
    assert "Weekly summary" in mailbox.sent[0].subject and "hours saved" in mailbox.sent[0].text
    assert f"/p/{product.id}/insights" in mailbox.sent[0].text
    assert await send_weekly(sessions, mailbox, Settings(), now) == 0  # not twice in a week
    assert len(mailbox.sent) == 2


async def test_quiet_week_sends_nothing(
    sessions: async_sessionmaker[AsyncSession], session: AsyncSession, mailbox: MemoryEmail
) -> None:
    product = await make_product(session)
    await make_user(session, product, "owner")
    assert await send_weekly(sessions, mailbox, Settings(), datetime.now(UTC)) == 0
    assert mailbox.sent == []


async def test_plan_progress_per_role(client: AsyncClient, session: AsyncSession) -> None:
    from showpath_api.models import Customer, CustomerProgress, Plan, PlanItem, Role

    product = await make_product(session)
    workflow, _ = await _workflow_with_step(session, product)
    await set_company(session, product.company_id)
    role = Role(
        company_id=product.company_id, product_id=product.id, key="accountant", name="Accountant"
    )
    session.add(role)
    await session.flush()
    plan = Plan(company_id=product.company_id, product_id=product.id, role_id=role.id)
    session.add(plan)
    await session.flush()
    item = PlanItem(
        company_id=product.company_id, plan_id=plan.id, workflow_id=workflow.id, position=1
    )
    customer = Customer(company_id=product.company_id, email="a@example.com", name="A")
    session.add_all([item, customer])
    await session.flush()
    session.add(CustomerProgress(company_id=product.company_id, customer_id=customer.id, plan_item_id=item.id, state="done"))  # fmt: skip
    await session.commit()
    await sign_in(client, session, product, "owner")
    rows = (await client.get(f"/products/{product.id}/insights/plans")).json()
    assert rows == [
        {
            "role": "Accountant",
            "customers": 1,
            "tasks": 1,
            "done": 1,
            "taught": 0,
            "percent_done": 100,
        }
    ]
