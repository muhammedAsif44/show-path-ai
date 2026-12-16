"""The command:  uv run evals run --product orvynpms   (or: pnpm run eval)

Exit code 0 = all scores meet evals/thresholds.yaml, 1 = a score is too low, 2 = something to
fix first (missing keys, a typo in a data file, the API is not running).
"""

import argparse
import asyncio
import sys
from datetime import date
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from livekit.agents.utils import http_context
from PIL import Image

from showpath_agent.config import Settings, get_settings
from showpath_agent.evals.asker import LlmAsker
from showpath_agent.evals.data import (
    EvalDataError,
    load_questions,
    load_thresholds,
    load_workflow_expectations,
)
from showpath_agent.evals.judge import LlmJudge
from showpath_agent.evals.report import (
    Meta,
    failed_measures,
    render_markdown,
    render_table,
    write_report,
)
from showpath_agent.evals.runner import ALL_PARTS, run_exam
from showpath_agent.evals.tools import build_exam_tools
from showpath_agent.eyes.frame_sampler import FrameSampler
from showpath_agent.eyes.page_detector import PageDetector
from showpath_agent.eyes.privacy_blur import OcrLine, PrivacyBlur, RapidOcrEngine
from showpath_agent.eyes.screen_watcher import ScreenWatcher
from showpath_agent.knowledge_client import KnowledgeClient, KnowledgeError, find_product_id
from showpath_agent.meeting_state import MeetingState
from showpath_agent.prompts import build_instructions
from showpath_agent.providers.errors import ProviderConfigError
from showpath_agent.providers.factory import LLM_BUILDERS
from showpath_agent.providers.llm import build_judge_llm
from showpath_agent.providers.vision import FakeVision, VisionError, build_vision

DEFAULT_FOLDER = Path(__file__).resolve().parents[5] / "evals"


class NoOcr:
    """The question exam has no screen: nothing to read."""

    def read(self, image: Image.Image) -> list[OcrLine]:
        return []


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="evals", description="Score Maya with a fixed exam.")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run the exam and print the scores")
    run.add_argument("--product", required=True, help='product slug, for example "orvynpms"')
    run.add_argument(
        "--only", default=",".join(ALL_PARTS), help="comma list of: pages,questions,workflows"
    )
    run.add_argument("--evals-dir", type=Path, default=DEFAULT_FOLDER)
    run.add_argument(
        "--no-report", action="store_true", help="do not write evals/reports/<date>.md"
    )
    return parser.parse_args(argv)


def meta_for(settings: Settings, product: str) -> Meta:
    brain = settings.groq_llm_model if settings.llm_provider == "groq" else settings.llm_model
    judge = settings.eval_judge_model or (
        settings.groq_llm_model if settings.eval_judge_provider == "groq" else settings.llm_model
    )
    return Meta(
        product,
        f"{settings.llm_provider}:{brain}",
        f"{settings.eval_judge_provider}:{judge}",
        settings.vision_model or "-",
    )


async def run(args: argparse.Namespace) -> int:
    parts = {p.strip() for p in args.only.split(",") if p.strip()}
    unknown = parts - set(ALL_PARTS)
    if unknown:
        print(f"Unknown part(s): {', '.join(sorted(unknown))}. Choose from: {', '.join(ALL_PARTS)}")
        return 2
    folder: Path = args.evals_dir
    settings = get_settings()
    try:
        questions = load_questions(folder)
        expectations = load_workflow_expectations(folder)
        thresholds = load_thresholds(folder)
        product_id = await find_product_id(
            settings.api_base_url, settings.internal_token, args.product
        )
        client = KnowledgeClient(settings.api_base_url, settings.internal_token, product_id)
        brain = LLM_BUILDERS[settings.llm_provider](settings)
        judge_llm = build_judge_llm(settings)
        detector = None
        if "pages" in parts:
            detector = PageDetector(
                client,
                build_vision(settings),
                PrivacyBlur(RapidOcrEngine()),
                max_width=settings.eyes_max_width,
                candidates=settings.eyes_candidates,
                min_confidence=settings.eyes_min_confidence,
            )
    except (EvalDataError, ProviderConfigError, VisionError, KnowledgeError) as error:
        print(f"Cannot start: {error}")
        return 2

    state = MeetingState(
        meeting_id="eval", product_id=product_id, customer_name="Asif", role="admin"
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
        brain, build_exam_tools(watcher, client), build_instructions(state, settings.product_name)
    )
    print(f"Running the exam for {args.product}: {', '.join(sorted(parts))} ...")
    try:
        async with http_context.open():
            results = await run_exam(
                parts=parts,
                questions=questions,
                expectations=expectations,
                asker=asker,
                judge=LlmJudge(judge_llm),
                client=client,
                detector=detector,
                screens_dir=folder / "screens",
            )
    except (EvalDataError, KnowledgeError, ValueError) as error:
        print(f"Exam stopped: {error}")
        return 2
    finally:
        await client.aclose()

    print()
    print(render_table(results, thresholds))
    today = date.today()
    if not args.no_report:
        path = write_report(
            folder / "reports",
            render_markdown(results, thresholds, meta_for(settings, args.product), today),
            today,
        )
        print(f"\nReport with every failure: {path}")
    low = failed_measures(results, thresholds)
    if low:
        print(f"\nBELOW THE MINIMUM: {', '.join(low)}")
        return 1
    print("\nAll scores meet the minimum.")
    return 0


def main(argv: list[str] | None = None) -> int:
    load_dotenv(".env")
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    args = parse_args(argv)
    result: Any = asyncio.run(run(args))
    return int(result)


if __name__ == "__main__":
    raise SystemExit(main())
