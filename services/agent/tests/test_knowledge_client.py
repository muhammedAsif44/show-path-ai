import json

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


async def test_handoff_and_transcript_calls() -> None:
    seen: list[tuple[str, dict[str, object]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append((request.url.path, body))
        if request.url.path.endswith("/handoffs"):
            return httpx.Response(201, json={"handoff_id": "h1", "already_open": False})
        return httpx.Response(204)

    client = KnowledgeClient("http://api", "t", "p", transport=httpx.MockTransport(handler))
    await client.meeting_live("m")
    recent = [{"speaker": "customer", "text": "x" * 3000}]
    assert await client.create_handoff("m", "frustrated", "why?", "invoices", recent) == "h1"
    await client.handoff_state("m", "joined", "staff-1")
    await client.save_transcript(
        "m", [{"speaker": "staff", "name": "Anu", "text": "hi", "at_ms": 1}]
    )
    await client.aclose()
    paths = [path for path, _ in seen]
    assert paths == [
        "/internal/meetings/m/live",
        "/internal/meetings/m/handoffs",
        "/internal/meetings/m/handoff-state",
        "/internal/meetings/m/transcript",
    ]
    sent_recent = seen[1][1]["recent"]
    assert isinstance(sent_recent, list) and len(sent_recent[0]["text"]) == 2000
    assert seen[2][1] == {"product_id": "p", "state": "joined", "staff_identity": "staff-1"}


async def test_rating_is_sent_with_a_short_comment() -> None:
    seen: list[tuple[str, dict[str, object]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path, json.loads(request.content)))
        return httpx.Response(204)

    client = KnowledgeClient("http://api", "t", "p", transport=httpx.MockTransport(handler))
    await client.save_rating("m", 5, "x" * 900)
    await client.aclose()
    assert seen[0][0] == "/internal/meetings/m/rating"
    assert seen[0][1]["stars"] == 5 and len(str(seen[0][1]["comment"])) == 500
