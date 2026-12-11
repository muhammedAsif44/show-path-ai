from showpath_agent.eyes.page_detector import PageResult
from showpath_agent.tools import (
    NOT_SHARING,
    describe_page,
    format_results,
    format_workflow,
)
from tests.eyes_helpers import FakeOcr, fake_api, solid
from tests.test_screen_watcher import make


async def test_page_description_depends_on_sharing_and_result() -> None:
    watcher, _, _, _ = make()
    assert describe_page(watcher) == NOT_SHARING
    watcher.on_frame(solid(200))
    await watcher.refresh()
    assert 'Current page: "Invoices"' in describe_page(watcher)
    watcher.current = PageResult(page_id=None, confidence=0.1)
    assert "not sure" in describe_page(watcher)


def test_formatting_search_results() -> None:
    assert "not sure" in format_results([])
    text = format_results([{"kind": "document", "heading": "Invoices", "text": "Press New."}])
    assert text == "[document] Invoices: Press New."


async def test_formatting_workflows() -> None:
    api = fake_api()
    text = format_workflow(await api.workflow("create invoice"))
    assert "Task: Create invoice" in text and "Step 1: Open Sales (target: Sales)" in text
    assert "not sure" in format_workflow(None)


def test_unused_import_guard() -> None:
    assert FakeOcr().lines == []
