"""Score page detection against your screenshots: `pnpm run eval:pages -- <product_id>`.

Reads evals/screens/labels.json (a map: "file.png": "page-key") and runs the SAME PageDetector the
meeting uses (OCR blur, then the vision model) on every picture. Prints accuracy and every miss.
This calls the real vision model, so it needs GEMINI_API_KEY, SHOWPATH_AGENT_VISION_MODEL, the API
running (pnpm run dev:api) and the page cards loaded (pnpm run seed:knowledge).
"""

import asyncio
import json
import sys
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv
from PIL import Image

from showpath_agent.eyes.page_detector import PageDetector

DEFAULT_DIR = Path(__file__).resolve().parents[4] / "evals" / "screens"


class LabelsError(ValueError):
    """labels.json is missing or not in the expected shape."""


@dataclass
class Report:
    total: int = 0
    correct: int = 0
    misses: list[tuple[str, str, str | None]] = field(default_factory=list)
    # Pictures the AI could not answer at all (Google busy, network). Not counted as wrong answers.
    errors: list[tuple[str, str]] = field(default_factory=list)

    @property
    def accuracy(self) -> float:
        """Correct out of the pictures that got an answer."""
        answered = self.total - len(self.errors)
        return self.correct / answered if answered else 0.0


def load_labels(folder: Path) -> dict[str, str]:
    path = folder / "labels.json"
    if not path.is_file():
        raise LabelsError(f"{path} not found. See evals/screens/README.md.")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in data.items()
    ):
        raise LabelsError('labels.json must look like {"invoices.png": "invoices-list"}')
    missing = [name for name in data if not (folder / name).is_file()]
    if missing:
        raise LabelsError(f"labelled files not found: {', '.join(missing[:5])}")
    return data


async def score(folder: Path, detector: PageDetector) -> Report:
    report = Report()
    for name, expected in load_labels(folder).items():
        report.total += 1
        try:
            with Image.open(folder / name) as picture:
                result = await detector.from_image(picture.convert("RGB"))
        except Exception as error:  # one busy answer must not stop the whole exam
            report.errors.append((name, str(error)[:120]))
            continue
        if result.page_id == expected:
            report.correct += 1
        else:
            report.misses.append((name, expected, result.page_id))
    return report


def parse_args(args: list[str]) -> tuple[Path, str]:
    """(folder, product id) from the command line. pnpm passes a lone "--" through: ignored.
    Raises LabelsError with a clear message if the product id is missing or not a UUID."""
    args = [a for a in args if a != "--"]
    folders = [Path(a) for a in args if Path(a).is_dir()]
    ids = [a for a in args if not Path(a).is_dir()]
    if not ids:
        raise LabelsError("Usage: pnpm run eval:pages -- <product_id> [folder]")
    try:
        uuid.UUID(ids[0])
    except ValueError:
        raise LabelsError(
            f"{ids[0]!r} is not a product id (a UUID). `pnpm run db:seed` prints it."
        ) from None
    return (folders[0] if folders else DEFAULT_DIR), ids[0]


async def main(args: list[str]) -> int:
    from showpath_agent.config import get_settings
    from showpath_agent.eyes.privacy_blur import PrivacyBlur, RapidOcrEngine
    from showpath_agent.knowledge_client import KnowledgeClient
    from showpath_agent.providers.vision import build_vision

    load_dotenv()
    settings = get_settings()
    try:
        folder, product_id = parse_args(args)
    except LabelsError as error:
        print(error)
        return 2
    knowledge = KnowledgeClient(settings.api_base_url, settings.internal_token, product_id)
    detector = PageDetector(
        knowledge,
        build_vision(settings),
        PrivacyBlur(RapidOcrEngine()),
        max_width=settings.eyes_max_width,
        candidates=settings.eyes_candidates,
        min_confidence=settings.eyes_min_confidence,
    )
    try:
        report = await score(folder, detector)
    except LabelsError as error:
        print(error)
        return 2
    finally:
        await knowledge.aclose()
    answered = report.total - len(report.errors)
    print(f"Page detection: {report.correct}/{answered} correct ({report.accuracy:.0%})")
    if report.errors:
        print(f"  {len(report.errors)} of {report.total} pictures got no answer (not counted):")
        for name, why in report.errors:
            print(f"  NO ANSWER {name}: {why}")
    for name, expected, got in report.misses:
        print(f"  MISS {name}: expected {expected}, got {got}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(sys.argv[1:])))
