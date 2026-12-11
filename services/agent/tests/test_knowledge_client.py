import httpx
import pytest

from showpath_agent.knowledge_client import KnowledgeClient, KnowledgeError
from tests.eyes_helpers import fake_api


async def test_search_workflow_pages() -> None:
    api = fake_api()
    assert (await api.search("invoice"))[0]["kind"] == "document"
    workflow = await api.workflow("create invoice")
    assert workflow is not None and workflow["name"] == "Create invoice"
    assert await api.workflow("missing") is None
    page = await api.match_page("/invoices", None)
    assert page is not None and page[0]["key"] == "invoices-list"
    assert await api.match_page("/nowhere", None) is None
    assert len(await api.list_pages(8)) == 2


async def test_wrong_token_is_an_error() -> None:
    bad = KnowledgeClient(
        "http://api", "wrong", "p", transport=httpx.MockTransport(lambda r: httpx.Response(401))
    )
    with pytest.raises(KnowledgeError):
        await bad.search("x")


async def test_network_failure_is_an_error() -> None:
    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    client = KnowledgeClient("http://api", "t", "p", transport=httpx.MockTransport(boom))
    with pytest.raises(KnowledgeError):
        await client.list_pages(5)
