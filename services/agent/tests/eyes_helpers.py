"""Small fakes shared by the eyes tests."""

import json

import httpx
from PIL import Image

from showpath_agent.eyes.privacy_blur import OcrLine
from showpath_agent.knowledge_client import KnowledgeClient

PAGES = [
    {
        "key": "invoices-list",
        "title": "Invoices",
        "headings": ["Invoices"],
        "description": "List of invoices",
        "elements": [],
    },
    {
        "key": "dashboard",
        "title": "Dashboard",
        "headings": ["Dashboard"],
        "description": "Home",
        "elements": [],
    },
]


def solid(colour: int, size: tuple[int, int] = (320, 200)) -> Image.Image:
    return Image.new("RGB", size, (colour, colour, colour))


class FakeOcr:
    def __init__(self, lines: list[OcrLine] | None = None, fail: bool = False) -> None:
        self.lines = lines or []
        self.fail = fail

    def read(self, image: Image.Image) -> list[OcrLine]:
        if self.fail:
            raise RuntimeError("ocr broke")
        return self.lines


def fake_api() -> KnowledgeClient:
    """A KnowledgeClient wired to an in-memory fake of the /internal endpoints."""

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.headers.get("authorization") != "Bearer tok":
            return httpx.Response(401)
        if path == "/internal/knowledge/search":
            return httpx.Response(
                200,
                json={
                    "results": [
                        {"kind": "document", "heading": "Invoices", "text": "Press New Invoice."}
                    ]
                },
            )
        if path.startswith("/internal/workflows/"):
            if path.endswith("/missing"):
                return httpx.Response(404)
            return httpx.Response(
                200,
                json={
                    "name": "Create invoice",
                    "description": "Make one",
                    "steps": [{"narration": "Open Sales", "target": "Sales", "optional": False}],
                },
            )
        if path == "/internal/pages/match":
            body = json.loads(request.content)
            if body["url"] == "/invoices":
                return httpx.Response(200, json={"match": PAGES[0], "score": 0.9})
            return httpx.Response(200, json={"match": None, "score": None})
        if path.startswith("/internal/pages/"):
            return httpx.Response(200, json={"pages": PAGES})
        return httpx.Response(404)

    return KnowledgeClient("http://api", "tok", "product-1", transport=httpx.MockTransport(handler))
