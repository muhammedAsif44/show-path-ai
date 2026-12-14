import json
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from showpath_api.db.session import set_company
from showpath_api.knowledge.embeddings import FakeEmbeddingProvider
from showpath_api.knowledge.search import search
from showpath_api.knowledge.seed import SeedError, load_seed, read_seed
from showpath_api.models import Chunk, PageCard, Workflow, WorkflowStep
from tests.helpers import make_product

SEED = Path(__file__).resolve().parents[3] / "evals" / "seed" / "orvynpms"


async def counts(sessions: async_sessionmaker[AsyncSession], company_id: object) -> dict[str, int]:
    async with sessions() as s:
        await set_company(s, company_id)  # type: ignore[arg-type]
        out = {}
        for name, model in (
            ("pages", PageCard),
            ("flows", Workflow),
            ("steps", WorkflowStep),
            ("chunks", Chunk),
        ):
            out[name] = int(await s.scalar(select(func.count()).select_from(model)) or 0)
        return out


def test_the_shipped_seed_files_are_valid() -> None:
    pages, flows = read_seed(SEED, "orvynpms")
    assert len(pages) == 14 and len(flows) == 12


async def test_loads_pages_tasks_and_search_rows_and_reload_does_not_duplicate(
    sessions: async_sessionmaker[AsyncSession], session: AsyncSession
) -> None:
    product = await make_product(session)
    fake = FakeEmbeddingProvider()
    result = await load_seed(sessions, fake, "orvynpms", SEED)
    assert (result.pages, result.workflows, result.steps) == (14, 12, 20)
    assert result.examples_left == 0  # real notes, no EXAMPLE markers left
    first = await counts(sessions, product.company_id)
    assert first == {"pages": 14, "flows": 12, "steps": 20, "chunks": 26}

    await load_seed(sessions, fake, "orvynpms", SEED)
    assert await counts(sessions, product.company_id) == first


async def test_tasks_are_searchable(
    sessions: async_sessionmaker[AsyncSession], session: AsyncSession
) -> None:
    product = await make_product(session)
    await load_seed(sessions, FakeEmbeddingProvider(), "orvynpms", SEED)
    async with sessions() as s:
        await set_company(s, product.company_id)
        [hit, *_] = await search(
            s, FakeEmbeddingProvider(), product.id, "record a payment", limit=3
        )
    assert hit.kind == "workflow" and hit.source["key"] == "record-payment"


def write(folder: Path, pages: list[dict[str, object]], flows: list[dict[str, object]]) -> Path:
    (folder / "page_cards.json").write_text(json.dumps({"items": pages}), encoding="utf-8")
    (folder / "workflows.json").write_text(json.dumps({"items": flows}), encoding="utf-8")
    return folder


PAGE: dict[str, object] = {
    "id": "p1",
    "product_id": "orvynpms",
    "url_pattern": "/",
    "title": "Home",
    "headings": [],
    "description": "",
    "elements": [],
}
STEP = {
    "id": "1",
    "page_id": "p1",
    "target": {"text": "Go", "role": "button"},
    "narration": {"en": "Go."},
}
FLOW: dict[str, object] = {
    "id": "f1",
    "name": "Flow",
    "description": "",
    "example_questions": [],
    "steps": [STEP],
}


@pytest.mark.parametrize(
    ("pages", "flows", "message"),
    [
        ([PAGE], [{**FLOW, "steps": [{**STEP, "page_id": "nope"}]}], "unknown page_id"),
        ([PAGE, PAGE], [FLOW], "same id"),
        ([{**PAGE, "product_id": "other"}], [FLOW], "product_id must be"),
        ([{**PAGE, "title": ""}], [FLOW], "page_cards.json item 1"),
        ([PAGE], [{**FLOW, "steps": []}], "workflows.json item 1"),
    ],
)
def test_mistakes_in_the_files_give_clear_messages(
    tmp_path: Path, pages: list[dict[str, object]], flows: list[dict[str, object]], message: str
) -> None:
    with pytest.raises(SeedError, match=message):
        read_seed(write(tmp_path, pages, flows), "orvynpms")


def test_broken_json_is_reported(tmp_path: Path) -> None:
    (tmp_path / "page_cards.json").write_text("{ not json", encoding="utf-8")
    with pytest.raises(SeedError, match="not valid JSON"):
        read_seed(tmp_path, "orvynpms")


async def test_items_removed_from_the_files_are_removed_from_the_library(
    sessions: async_sessionmaker[AsyncSession], session: AsyncSession, tmp_path: Path
) -> None:
    product = await make_product(session)
    page2: dict[str, object] = {**PAGE, "id": "p2", "title": "Second"}
    flow2: dict[str, object] = {**FLOW, "id": "f2", "steps": [{**STEP, "page_id": "p2"}]}
    folder = write(tmp_path, [PAGE, page2], [FLOW, flow2])
    await load_seed(sessions, FakeEmbeddingProvider(), "orvynpms", folder)
    first = await counts(sessions, product.company_id)
    assert (first["pages"], first["flows"]) == (2, 2)

    write(tmp_path, [PAGE], [FLOW])
    await load_seed(sessions, FakeEmbeddingProvider(), "orvynpms", folder)
    after = await counts(sessions, product.company_id)
    assert after == {"pages": 1, "flows": 1, "steps": 1, "chunks": 2}
