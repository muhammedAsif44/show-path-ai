import json

import httpx
from showpath_protocol import ArrowTarget

from showpath_agent.guide_reporter import GuideReporter
from showpath_agent.guide_tools import format_page_explanation
from showpath_agent.messaging import build_arrow_clear, build_arrow_show, build_status


def reporter(status: int = 201, seen: list[httpx.Request] | None = None) -> GuideReporter:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        if request.headers.get("authorization") != "Bearer tok":
            return httpx.Response(401)
        return httpx.Response(status, json={"id": "11111111-1111-1111-1111-111111111111"})

    return GuideReporter(
        "http://api", "tok", "prod-1", "meet-1", transport=httpx.MockTransport(handler)
    )


async def test_reports_events_and_step_alerts_with_the_service_token() -> None:
    seen: list[httpx.Request] = []
    r = reporter(seen=seen)
    assert await r.event("click", "create-invoice", "s1", None)
    assert await r.step_alert("create-invoice", "s2", "button missing")
    first, second = (json.loads(request.content) for request in seen)
    assert seen[0].url.path == "/internal/guide-events" and first["meeting_id"] == "meet-1"
    assert seen[1].url.path == "/internal/step-alerts" and second["step_id"] == "s2"
    await r.aclose()


async def test_a_failing_api_never_raises() -> None:
    r = reporter(status=500)
    assert not await r.event("click", None, None, None)
    broken = GuideReporter(
        "http://api",
        "tok",
        "p",
        "m",
        transport=httpx.MockTransport(
            lambda request: (_ for _ in ()).throw(httpx.ConnectError("x"))
        ),
    )
    assert not await broken.step_alert("w", "s", "r")


def test_arrow_and_status_messages_are_valid_protocol() -> None:
    show = build_arrow_show("s1", "Click here", ArrowTarget(text="Sales", role="link"))
    assert show.type == "arrow.show" and show.mode == "dom" and show.target.text == "Sales"
    assert build_arrow_clear().step_id is None
    assert build_arrow_clear("s1").step_id == "s1"
    assert build_status("waiting_click").state == "waiting_click"


def test_page_explanation_comes_from_the_page_card() -> None:
    page = {
        "title": "Invoices",
        "description": "All invoices.",
        "elements": [{"name": "New Invoice", "role": "button", "purpose": "Start one"}],
    }
    text = format_page_explanation(page)
    assert "Page: Invoices. All invoices." in text and "'New Invoice' (button) - Start one" in text
    assert "not sure" in format_page_explanation(None)
