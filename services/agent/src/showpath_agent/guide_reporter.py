"""Tells the Showpath API what the GuideEngine did (guide events) and what is broken (step alerts).

Fire and forget: if the API is down, guiding must go on, so errors are only logged.
No screen text, frames or typed values are ever sent: only ids, a kind and a short fixed detail.
"""

import logging
from collections.abc import Mapping

import httpx

log = logging.getLogger("showpath_agent")

TIMEOUT_S = 10.0


class GuideReporter:
    def __init__(
        self,
        base_url: str,
        token: str,
        product_id: str,
        meeting_id: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._product_id = product_id
        self._meeting_id = meeting_id
        self._http = httpx.AsyncClient(
            base_url=base_url,
            headers={"Authorization": f"Bearer {token}"},
            timeout=TIMEOUT_S,
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def event(
        self, kind: str, workflow: str | None, step_id: str | None, detail: str | None
    ) -> bool:
        body = {
            "product_id": self._product_id,
            "meeting_id": self._meeting_id,
            "kind": kind,
            "workflow": workflow,
            "step_id": step_id,
            "detail": detail,
        }
        return await self._post("/internal/guide-events", body)

    async def step_alert(self, workflow: str, step_id: str, reason: str) -> bool:
        body = {
            "product_id": self._product_id,
            "workflow": workflow,
            "step_id": step_id,
            "reason": reason[:500],
        }
        return await self._post("/internal/step-alerts", body)

    async def _post(self, url: str, body: Mapping[str, str | None]) -> bool:
        try:
            response = await self._http.post(url, json=body)
        except httpx.HTTPError as error:
            log.warning("could not report to %s: %s", url, type(error).__name__)
            return False
        if response.status_code != 201:
            log.warning("report to %s answered HTTP %s", url, response.status_code)
            return False
        return True
