"""Talks to the Showpath API's private /internal endpoints (the knowledge library from P5).

Every call carries the service token. Nothing here touches the database directly.
"""

from typing import Any

import httpx

TIMEOUT_S = 10.0


class KnowledgeError(Exception):
    """The library could not be reached or answered with an error."""


class KnowledgeClient:
    def __init__(
        self,
        base_url: str,
        token: str,
        product_id: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._product_id = product_id
        self._http = httpx.AsyncClient(
            base_url=base_url,
            headers={"Authorization": f"Bearer {token}"},
            timeout=TIMEOUT_S,
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _call(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        try:
            response = await self._http.request(method, url, **kwargs)
        except httpx.HTTPError as error:
            raise KnowledgeError(type(error).__name__) from None
        if response.status_code >= 500 or response.status_code in (401, 403):
            raise KnowledgeError(f"HTTP {response.status_code}")
        return response

    async def presenter(self) -> dict[str, Any]:
        """The company's presenter settings (name, greeting, tone, voice, arrow colour)."""
        response = await self._call("GET", f"/internal/presenter/{self._product_id}")
        if response.status_code != 200:
            raise KnowledgeError(f"HTTP {response.status_code}")
        settings: dict[str, Any] = response.json()
        return settings

    async def teach_event(
        self, meeting_id: str, kind: str, data: dict[str, Any], screenshot_b64: str | None
    ) -> None:
        body = {
            "product_id": self._product_id,
            "meeting_id": meeting_id,
            "kind": kind,
            "data": data,
            "screenshot_b64": screenshot_b64,
        }
        response = await self._call("POST", "/internal/teach/events", json=body)
        if response.status_code != 204:
            raise KnowledgeError(f"HTTP {response.status_code}")

    async def teach_finish(self, meeting_id: str) -> None:
        body = {"product_id": self._product_id, "meeting_id": meeting_id}
        response = await self._call("POST", "/internal/teach/finish", json=body)
        if response.status_code != 202:
            raise KnowledgeError(f"HTTP {response.status_code}")

    async def save_usage(self, meeting_id: str, usage: dict[str, float]) -> None:
        body = {"product_id": self._product_id, "usage": usage}
        response = await self._call("POST", f"/internal/meetings/{meeting_id}/usage", json=body)
        if response.status_code != 204:
            raise KnowledgeError(f"HTTP {response.status_code}")

    async def save_rating(self, meeting_id: str, stars: int, comment: str) -> None:
        """The customer's rating (1 to 5 stars, optional comment). The API blurs the comment."""
        body = {"product_id": self._product_id, "stars": stars, "comment": comment[:500]}
        response = await self._call("POST", f"/internal/meetings/{meeting_id}/rating", json=body)
        if response.status_code != 204:
            raise KnowledgeError(f"HTTP {response.status_code}")

    async def meeting_plan(self, meeting_id: str) -> dict[str, Any]:
        """The customer's learning plan with saved progress (also from earlier meetings)."""
        response = await self._call(
            "GET", f"/internal/meetings/{meeting_id}/plan", params={"product_id": self._product_id}
        )
        if response.status_code != 200:
            raise KnowledgeError(f"HTTP {response.status_code}")
        plan: dict[str, Any] = response.json()
        return plan

    async def set_role(self, meeting_id: str, role: str) -> dict[str, Any] | None:
        """Save the role the customer told us. None: not one of the product's roles."""
        body = {"product_id": self._product_id, "role": role}
        response = await self._call("PUT", f"/internal/meetings/{meeting_id}/role", json=body)
        if response.status_code == 422:
            return None
        if response.status_code != 200:
            raise KnowledgeError(f"HTTP {response.status_code}")
        plan: dict[str, Any] = response.json()
        return plan

    async def save_progress(self, meeting_id: str, item_id: str, state: str) -> str:
        body = {"product_id": self._product_id, "state": state}
        url = f"/internal/meetings/{meeting_id}/progress/{item_id}"
        response = await self._call("PUT", url, json=body)
        if response.status_code != 200:
            raise KnowledgeError(f"HTTP {response.status_code}")
        return str(response.json()["state"])

    async def end_meeting(self, meeting_id: str, questions: list[dict[str, object]]) -> None:
        """The meeting is over: the API marks it ended and sends the recap email."""
        body = {"product_id": self._product_id, "questions": questions}
        response = await self._call("POST", f"/internal/meetings/{meeting_id}/end", json=body)
        if response.status_code != 202:
            raise KnowledgeError(f"HTTP {response.status_code}")

    async def meeting_live(self, meeting_id: str) -> None:
        """The customer is here: the meeting shows on the admin Live meetings page."""
        body = {"product_id": self._product_id}
        response = await self._call("POST", f"/internal/meetings/{meeting_id}/live", json=body)
        if response.status_code != 204:
            raise KnowledgeError(f"HTTP {response.status_code}")

    async def create_handoff(
        self,
        meeting_id: str,
        reason: str,
        last_question: str,
        page_key: str | None,
        recent: list[dict[str, str]],
    ) -> str:
        """Ask for a person from the team. Returns the handoff id."""
        body = {
            "product_id": self._product_id,
            "reason": reason,
            "last_question": last_question[:1000],
            "page_key": page_key,
            "recent": [{**line, "text": line["text"][:2000]} for line in recent[-12:]],
        }
        response = await self._call("POST", f"/internal/meetings/{meeting_id}/handoffs", json=body)
        if response.status_code not in (200, 201):
            raise KnowledgeError(f"HTTP {response.status_code}")
        return str(response.json()["handoff_id"])

    async def handoff_state(self, meeting_id: str, state: str, staff_identity: str | None) -> None:
        body = {"product_id": self._product_id, "state": state, "staff_identity": staff_identity}
        url = f"/internal/meetings/{meeting_id}/handoff-state"
        response = await self._call("POST", url, json=body)
        if response.status_code != 204:
            raise KnowledgeError(f"HTTP {response.status_code}")

    async def save_transcript(self, meeting_id: str, lines: list[dict[str, object]]) -> None:
        body = {"product_id": self._product_id, "lines": lines}
        url = f"/internal/meetings/{meeting_id}/transcript"
        response = await self._call("POST", url, json=body)
        if response.status_code != 204:
            raise KnowledgeError(f"HTTP {response.status_code}")

    async def search(self, question: str, limit: int = 5) -> list[dict[str, Any]]:
        response = await self._call(
            "POST",
            "/internal/knowledge/search",
            json={"product_id": self._product_id, "question": question[:1000], "limit": limit},
        )
        if response.status_code != 200:
            raise KnowledgeError(f"HTTP {response.status_code}")
        results: list[dict[str, Any]] = response.json()["results"]
        return results

    async def workflow(self, name: str) -> dict[str, Any] | None:
        response = await self._call("GET", f"/internal/workflows/{self._product_id}/{name}")
        if response.status_code == 404:
            return None
        if response.status_code != 200:
            raise KnowledgeError(f"HTTP {response.status_code}")
        workflow: dict[str, Any] = response.json()
        return workflow

    async def match_page(
        self, url: str | None, headings: list[str] | None
    ) -> tuple[dict[str, Any], float] | None:
        response = await self._call(
            "POST",
            "/internal/pages/match",
            json={"product_id": self._product_id, "url": url, "headings": headings},
        )
        if response.status_code != 200:
            raise KnowledgeError(f"HTTP {response.status_code}")
        body = response.json()
        if body["match"] is None:
            return None
        return body["match"], float(body["score"])

    async def list_pages(self, limit: int) -> list[dict[str, Any]]:
        response = await self._call(
            "GET", f"/internal/pages/{self._product_id}", params={"limit": limit}
        )
        if response.status_code != 200:
            raise KnowledgeError(f"HTTP {response.status_code}")
        pages: list[dict[str, Any]] = response.json()["pages"]
        return pages


async def find_product_id(base_url: str, token: str, slug: str) -> str:
    """The product id for a slug like "orvynpms" (asks the API, which knows the database)."""
    try:
        async with httpx.AsyncClient(
            base_url=base_url, headers={"Authorization": f"Bearer {token}"}, timeout=TIMEOUT_S
        ) as http:
            response = await http.get(f"/internal/products/{slug}")
    except httpx.HTTPError as error:
        raise KnowledgeError(
            f"cannot reach the API at {base_url} ({type(error).__name__})"
        ) from None
    if response.status_code == 404:
        raise KnowledgeError(f"no product with the slug {slug!r}")
    if response.status_code != 200:
        raise KnowledgeError(
            f"the API answered HTTP {response.status_code} (check the internal token)"
        )
    return str(response.json()["id"])
