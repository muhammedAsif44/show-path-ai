"""The AI that writes the draft texts. Behind one interface: Gemini or Groq (free), or Claude."""

import json
from typing import Protocol, TypeVar

import httpx
from pydantic import BaseModel

from showpath_api.config import get_settings
from showpath_api.schemas.teach import Written


class DraftError(Exception):
    """A plain reason shown to the person in the admin panel."""


T = TypeVar("T", bound=BaseModel)


class Drafter(Protocol):
    async def write(self, system: str, recording: str) -> Written: ...


GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"


class ChatDrafter:
    """Any provider with an OpenAI-style chat address (Groq, Gemini)."""

    def __init__(self, api_key: str, model: str, url: str = GROQ_URL) -> None:
        self._api_key, self._model, self._url = api_key, model, url

    async def write(self, system: str, recording: str) -> Written:
        return await self.ask(system, recording, Written)

    async def ask(self, system: str, text: str, output: type[T]) -> T:
        schema = json.dumps(output.model_json_schema())
        body = {
            "model": self._model,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": f"{system}\nAnswer as JSON that fits: {schema}"},
                {"role": "user", "content": text},
            ],
        }
        try:
            async with httpx.AsyncClient(timeout=120) as client:
                response = await client.post(
                    self._url,
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json=body,
                )
        except httpx.HTTPError:
            raise DraftError("Could not reach the AI service. Press Build again.") from None
        if response.status_code == 429 and "per day" in response.text:
            raise DraftError("The free AI daily limit is used up. Press Build again tomorrow.")
        if response.status_code in (413, 429):
            raise DraftError(
                "The free AI limit was hit (or the session is too long). "
                "Wait a minute and press Build again."
            )
        if response.status_code != 200:
            raise DraftError(f"The AI service answered with error {response.status_code}.")
        try:
            return output.model_validate_json(response.json()["choices"][0]["message"]["content"])
        except (ValueError, KeyError, IndexError):
            raise DraftError("The AI answer was not usable. Press Build again.") from None


class AnthropicDrafter:
    def __init__(self, api_key: str, model: str) -> None:
        self._api_key, self._model = api_key, model

    async def write(self, system: str, recording: str) -> Written:
        return await self.ask(system, recording, Written)

    async def ask(self, system: str, text: str, output: type[T]) -> T:
        from anthropic import AnthropicError, AsyncAnthropic

        try:
            async with AsyncAnthropic(api_key=self._api_key) as client:
                response = await client.messages.parse(
                    model=self._model,
                    max_tokens=16000,
                    system=system,
                    messages=[{"role": "user", "content": text}],
                    output_format=output,
                )
        except (AnthropicError, ValueError):
            raise DraftError("The AI service failed. Press Build again.") from None
        if response.stop_reason != "end_turn" or response.parsed_output is None:
            raise DraftError("The AI answer was not usable. Press Build again.")
        return response.parsed_output


def get_drafter() -> "ChatDrafter | AnthropicDrafter":
    """Both also have ask(): any JSON answer (used by the learning-plan draft too)."""
    s = get_settings()
    if s.teach_llm_provider == "anthropic":
        key = s.anthropic_api_key.get_secret_value()
        if not key:
            raise DraftError("SHOWPATH_API_ANTHROPIC_API_KEY is not set in services/api/.env.")
        return AnthropicDrafter(key, s.teach_llm_model or "claude-opus-5-5")
    if s.teach_llm_provider == "gemini":
        key = s.gemini_api_key.get_secret_value()
        if not key:
            raise DraftError("SHOWPATH_API_GEMINI_API_KEY is not set in services/api/.env.")
        return ChatDrafter(key, s.teach_llm_model or "gemini-3.5-flash-lite", GEMINI_URL)
    key = s.groq_api_key.get_secret_value()
    if not key:
        raise DraftError("SHOWPATH_API_GROQ_API_KEY is not set in services/api/.env.")
    return ChatDrafter(key, s.teach_llm_model or "openai/gpt-oss-120b")
