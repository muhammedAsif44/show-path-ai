"""Load page cards and workflows from JSON files into the database, and make them searchable.

  pnpm run seed:knowledge
  (= uv run python -m showpath_api.knowledge.seed --product orvynpms
      --folder ../../evals/seed/orvynpms)

Files are checked with the shared protocol schemas (PageCard, Workflow). Loading again updates
the rows (matched by "id"), it never duplicates. Search rows for pages and tasks are rebuilt.
"""

import argparse
import asyncio
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from showpath_protocol import PageCard as PageCardSchema
from showpath_protocol import Workflow as WorkflowSchema
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from showpath_api.db.session import get_engine, get_sessionmaker, set_company
from showpath_api.knowledge.embeddings import EmbeddingProvider, get_embedding_provider
from showpath_api.models import Chunk, PageCard, Product, Workflow, WorkflowStep


class SeedError(ValueError):
    """The seed files are wrong. The message says which item and what to fix."""


@dataclass
class SeedResult:
    pages: int
    workflows: int
    steps: int
    examples_left: int


def _items(path: Path) -> list[dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SeedError(f"{path.name} is missing") from None
    except json.JSONDecodeError as error:
        raise SeedError(f"{path.name} is not valid JSON (line {error.lineno})") from None
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise SeedError(f'{path.name} needs an "items" list')
    return items


def read_seed(folder: Path, product_slug: str) -> tuple[list[PageCardSchema], list[WorkflowSchema]]:
    pages, flows = [], []
    for i, item in enumerate(_items(folder / "page_cards.json"), start=1):
        try:
            page = PageCardSchema.model_validate(item)
        except ValidationError as error:
            raise SeedError(f"page_cards.json item {i}: {error.errors()[0]['msg']}") from None
        if page.product_id != product_slug:
            raise SeedError(f"page_cards.json item {i}: product_id must be {product_slug!r}")
        pages.append(page)
    for i, item in enumerate(_items(folder / "workflows.json"), start=1):
        try:
            flows.append(WorkflowSchema.model_validate(item))
        except ValidationError as error:
            raise SeedError(f"workflows.json item {i}: {error.errors()[0]['msg']}") from None
    page_ids = [p.id for p in pages]
    if len(set(page_ids)) != len(page_ids):
        raise SeedError("page_cards.json: two pages have the same id")
    for flow in flows:
        for step in flow.steps:
            if step.page_id not in page_ids:
                raise SeedError(
                    f"workflow {flow.id!r} step {step.id!r}: unknown page_id {step.page_id!r}"
                )
    return pages, flows


def _page_text(page: PageCardSchema) -> str:
    lines = [f"Page: {page.title} ({page.url_pattern})", page.description]
    lines += [f"{e.name} ({e.role}): {e.purpose}" for e in page.elements]
    return "\n".join(line for line in lines if line)


def _flow_text(flow: WorkflowSchema) -> str:
    lines = [f"Task: {flow.name}", flow.description]
    lines += [f"Question: {q}" for q in flow.example_questions]
    lines += [f"{n}. {s.narration.en}" for n, s in enumerate(flow.steps, start=1)]
    return "\n".join(line for line in lines if line)


def count_examples(pages: list[PageCardSchema], flows: list[WorkflowSchema]) -> int:
    texts = [p.model_dump_json() for p in pages] + [f.model_dump_json() for f in flows]
    return sum(1 for t in texts if "EXAMPLE" in t)


async def load_seed(
    sessions: async_sessionmaker[AsyncSession],
    embedder: EmbeddingProvider,
    product_slug: str,
    folder: Path,
) -> SeedResult:
    pages, flows = read_seed(folder, product_slug)
    async with sessions() as session:
        product = await session.scalar(select(Product).where(Product.slug == product_slug))
        if product is None:
            raise SeedError(f"No product {product_slug!r}. Run `pnpm run db:seed` first.")
        company_id, product_id = product.company_id, product.id
        await set_company(session, company_id)

        page_rows: dict[str, PageCard] = {
            p.key: p
            for p in (
                await session.scalars(select(PageCard).where(PageCard.product_id == product_id))
            ).all()
        }
        for page in pages:
            row = page_rows.get(page.id) or PageCard(
                company_id=company_id, product_id=product_id, key=page.id
            )
            row.url_pattern, row.title, row.headings = (
                page.url_pattern,
                page.title,
                list(page.headings),
            )
            row.description = page.description
            row.elements = [e.model_dump() for e in page.elements]
            row.screenshot_key = page.screenshot_key
            row.menu_path = list(page.menu_path or [])
            session.add(row)
            page_rows[page.id] = row
        await session.flush()

        steps = 0
        for flow in flows:
            row_flow = await session.scalar(
                select(Workflow).where(Workflow.product_id == product_id, Workflow.key == flow.id)
            ) or Workflow(company_id=company_id, product_id=product_id, key=flow.id)
            row_flow.name, row_flow.description = flow.name, flow.description
            row_flow.example_questions = list(flow.example_questions)
            session.add(row_flow)
            await session.flush()
            await session.execute(
                delete(WorkflowStep).where(WorkflowStep.workflow_id == row_flow.id)
            )
            for order, step in enumerate(flow.steps, start=1):
                session.add(
                    WorkflowStep(
                        company_id=company_id,
                        product_id=product_id,
                        workflow_id=row_flow.id,
                        step_order=order,
                        key=step.id,
                        page_id=page_rows[step.page_id].id,
                        target=step.target.model_dump(exclude_none=True),
                        narration=step.narration.model_dump(exclude_none=True),
                        optional=step.optional,
                    )
                )
                steps += 1
        await session.flush()

        # Rebuild the search rows for pages and tasks of this product.
        await session.execute(
            delete(Chunk).where(
                Chunk.product_id == product_id, Chunk.kind.in_(["page_card", "workflow"])
            )
        )
        # Items removed from the files are removed from the library too (steps, then tasks,
        # then pages), so Maya never answers from a task or page you deleted.
        keep_flows = {f.id for f in flows}
        keep_pages = {p.id for p in pages}
        stale_flows = [
            w.id
            for w in (
                await session.scalars(select(Workflow).where(Workflow.product_id == product_id))
            ).all()
            if w.key not in keep_flows
        ]
        if stale_flows:
            await session.execute(
                delete(WorkflowStep).where(WorkflowStep.workflow_id.in_(stale_flows))
            )
            await session.execute(delete(Workflow).where(Workflow.id.in_(stale_flows)))
        for key, row in page_rows.items():
            if key not in keep_pages:
                await session.execute(delete(PageCard).where(PageCard.id == row.id))
        flow_rows = {
            w.key: w
            for w in (
                await session.scalars(select(Workflow).where(Workflow.product_id == product_id))
            ).all()
        }
        texts = [_page_text(p) for p in pages] + [_flow_text(f) for f in flows]
        vectors = await embedder.embed_documents(texts)
        for i, page in enumerate(pages):
            session.add(
                Chunk(
                    company_id=company_id,
                    product_id=product_id,
                    kind="page_card",
                    page_card_id=page_rows[page.id].id,
                    heading=page.title,
                    text=texts[i],
                    embedding=vectors[i],
                    model_id=embedder.model_id,
                )
            )
        for j, flow in enumerate(flows, start=len(pages)):
            session.add(
                Chunk(
                    company_id=company_id,
                    product_id=product_id,
                    kind="workflow",
                    workflow_id=flow_rows[flow.id].id,
                    heading=flow.name,
                    text=texts[j],
                    embedding=vectors[j],
                    model_id=embedder.model_id,
                )
            )
        await session.commit()
    return SeedResult(len(pages), len(flows), steps, count_examples(pages, flows))


async def main() -> int:
    parser = argparse.ArgumentParser(prog="showpath_api.knowledge.seed")
    parser.add_argument("--product", required=True, help='product slug, e.g. "orvynpms"')
    parser.add_argument(
        "--folder", required=True, help="folder with page_cards.json and workflows.json"
    )
    args = parser.parse_args()
    try:
        result = await load_seed(
            get_sessionmaker(), get_embedding_provider(), args.product, Path(args.folder)
        )
    except SeedError as error:
        print(f"Seed error: {error}")
        return 1
    finally:
        await get_engine().dispose()
    print(
        f"Loaded {result.pages} pages, {result.workflows} tasks, {result.steps} steps"
        f" for '{args.product}'."
    )
    if result.examples_left:
        print(
            f"WARNING: {result.examples_left} items still contain EXAMPLE text."
            " Replace them with real Orvyn PMS notes."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
