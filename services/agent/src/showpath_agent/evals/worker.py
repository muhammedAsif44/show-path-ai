"""Runs the tests that people start in the admin panel:  pnpm run dev:evals

It asks the API for a waiting test, asks Maya's brain every question (same tools and prompt
as a meeting, no voice), and sends the scores back. It reuses the exam (runner.py).
"""

import asyncio
import logging
from typing import Any

import httpx
from dotenv import load_dotenv
from livekit.agents.utils import http_context

from showpath_agent.config import Settings, get_settings
from showpath_agent.evals.asker import LlmAsker
from showpath_agent.evals.cli import DEFAULT_FOLDER, NoOcr
from showpath_agent.evals.data import Question, Thresholds, load_thresholds
from showpath_agent.evals.judge import LlmJudge
from showpath_agent.evals.report import minimum
from showpath_agent.evals.runner import QuestionResult, Results, run_exam
from showpath_agent.evals.tools import build_exam_tools
from showpath_agent.eyes.frame_sampler import FrameSampler
from showpath_agent.eyes.page_detector import PageDetector
from showpath_agent.eyes.privacy_blur import PrivacyBlur
from showpath_agent.eyes.screen_watcher import ScreenWatcher
from showpath_agent.knowledge_client import KnowledgeClient
from showpath_agent.meeting_state import MeetingState
from showpath_agent.presenter import Presenter
from showpath_agent.prompts import build_instructions
from showpath_agent.providers.factory import LLM_BUILDERS
from showpath_agent.providers.llm import build_judge_llm
from showpath_agent.providers.vision import FakeVision

log = logging.getLogger("showpath_agent")

POLL_S = 5.0
RETRIES = 3
RETRY_DELAY_S = 20.0  # free AI limits are counted per minute


def to_questions(items: list[dict[str, Any]]) -> list[Question]:
    return [
        Question(
            id=str(item["id"]),
            question=item["question"],
            workflow=item.get("workflow"),
            facts=item.get("facts") or [],
            should_say_not_sure=item.get("not_sure", False),
        )
        for item in items
    ]


def describe(r: QuestionResult) -> str:
    """One plain line for a question that failed."""
    text = r.question.question
    if r.error is not None:
        return f"{text} - no answer (the AI service was busy)"
    said = r.answer.text if r.answer else ""
    return f"{text} - expected: {r.expected}. She said: {said[:200]}"


def summarise(results: Results, thresholds: Thresholds) -> dict[str, Any]:
    """Passed only if every score is high enough AND every question got an answer."""
    scores = []
    for score in results.scores:
        lowest = minimum(thresholds, score.name)
        scores.append(
            {
                "name": score.name,
                "passed": score.passed,
                "total": score.total,
                "minimum": lowest,
                "ok": score.meets(lowest),
            }
        )
    unanswered = any(r.error is not None for r in results.questions)
    return {
        "status": "done",
        "passed": bool(scores) and all(s["ok"] for s in scores) and not unanswered,
        "scores": scores,
        "failures": [describe(r) for r in results.questions if r.failed or r.error],
    }


async def run_one(settings: Settings, job: dict[str, Any]) -> dict[str, Any]:
    client = KnowledgeClient(settings.api_base_url, settings.internal_token, job["product_id"])
    try:
        presenter = Presenter.from_api(await client.presenter())
        state = MeetingState(
            meeting_id="eval",
            product_id=job["product_id"],
            customer_name="Test customer",
            role="admin",
        )
        watcher = ScreenWatcher(
            PageDetector(client, FakeVision(), PrivacyBlur(NoOcr()), 1024, 30, 0.5),
            FrameSampler(6.0),
            min_interval_s=1,
            settle_s=0,
            filler_after_s=1,
            on_looking=lambda _looking: None,
            on_slow=lambda: None,
            log_fields={"meeting_id": "eval"},
        )
        asker = LlmAsker(
            LLM_BUILDERS[settings.llm_provider](settings),
            build_exam_tools(watcher, client),
            build_instructions(state, job["product_name"], presenter),
        )
        async with http_context.open():
            results = await run_exam(
                parts={"questions"},
                questions=to_questions(job["questions"]),
                expectations=[],
                asker=asker,
                judge=LlmJudge(build_judge_llm(settings)),
                client=client,
                detector=None,
                screens_dir=DEFAULT_FOLDER,
                retries=RETRIES,
                delay_s=RETRY_DELAY_S,
            )
        return summarise(results, load_thresholds(DEFAULT_FOLDER))
    finally:
        await client.aclose()


async def step(settings: Settings, api: httpx.AsyncClient) -> bool:
    """Run one waiting test. False = nothing to do."""
    response = await api.post("/internal/evals/claim")
    response.raise_for_status()
    job = response.json()
    if job is None:
        return False
    log.info("test started: %s questions", len(job["questions"]))
    try:
        result = await run_one(settings, job)
    except Exception as error:
        log.exception("test failed")
        result = {"status": "failed", "error": f"The test could not run: {str(error)[:300]}"}
    body = {"product_id": job["product_id"], **result}
    (await api.post(f"/internal/evals/{job['run_id']}/result", json=body)).raise_for_status()
    log.info("test finished: passed=%s", result.get("passed", False))
    return True


async def main() -> None:
    settings = get_settings()
    headers = {"Authorization": f"Bearer {settings.internal_token}"}
    print("Waiting for tests from the admin panel. Stop with Ctrl+C.", flush=True)
    async with httpx.AsyncClient(
        base_url=settings.api_base_url, headers=headers, timeout=30
    ) as api:
        while True:
            try:
                busy = await step(settings, api)
            except httpx.HTTPError as error:
                log.warning("cannot reach the API: %s", type(error).__name__)
                busy = False
            if not busy:
                await asyncio.sleep(POLL_S)


if __name__ == "__main__":
    load_dotenv(".env")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    asyncio.run(main())
