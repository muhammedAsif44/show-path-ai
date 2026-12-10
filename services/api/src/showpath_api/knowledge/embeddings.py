"""Embeddings: turn text into a list of numbers that stands for its meaning.

Behind a small interface (golden rule 6), so the model or company can change later.
- FastEmbedProvider: runs a free model on this computer (downloaded once, about 67 MB). No API key.
- FakeEmbeddingProvider: for tests. Same words -> similar numbers. No download, no network.
"""

import asyncio
import hashlib
import math
import re
from functools import lru_cache
from typing import Any, Protocol

from showpath_api.config import Settings, get_settings
from showpath_api.models.knowledge import EMBEDDING_DIM


class EmbeddingProvider(Protocol):
    model_id: str
    dim: int

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Numbers for pieces of knowledge (chunks)."""
        ...

    async def embed_query(self, text: str) -> list[float]:
        """Numbers for a question. Some models encode questions slightly differently."""
        ...


class FastEmbedProvider:
    def __init__(self, model_name: str) -> None:
        self.model_id = f"fastembed/{model_name}"
        self.dim = EMBEDDING_DIM
        self._model_name = model_name
        self._model: Any = None

    def _load(self) -> Any:
        if self._model is None:
            from fastembed import TextEmbedding  # imported late: loading the model takes time

            self._model = TextEmbedding(model_name=self._model_name)
        return self._model

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        def run() -> list[list[float]]:
            return [[float(x) for x in v] for v in self._load().passage_embed(texts)]

        return await asyncio.to_thread(run)  # CPU work: keep the server responsive

    async def embed_query(self, text: str) -> list[float]:
        def run() -> list[float]:
            return [float(x) for x in next(iter(self._load().query_embed(text)))]

        return await asyncio.to_thread(run)


_WORD = re.compile(r"[a-z0-9]+")


class FakeEmbeddingProvider:
    """Bag of words hashed into EMBEDDING_DIM numbers, then scaled to length 1."""

    model_id = "fake/bag-of-words"
    dim = EMBEDDING_DIM

    def vector(self, text: str) -> list[float]:
        values = [0.0] * self.dim
        for word in _WORD.findall(text.lower()):
            slot = int(hashlib.sha256(word.encode()).hexdigest(), 16) % self.dim
            values[slot] += 1.0
        norm = math.sqrt(sum(v * v for v in values)) or 1.0
        return [v / norm for v in values]

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.vector(t) for t in texts]

    async def embed_query(self, text: str) -> list[float]:
        return self.vector(text)


def build_embedding_provider(settings: Settings) -> EmbeddingProvider:
    if settings.embedding_provider == "fastembed":
        return FastEmbedProvider(settings.embedding_model)
    raise ValueError(f"unknown embedding provider: {settings.embedding_provider}")


@lru_cache
def get_embedding_provider() -> EmbeddingProvider:
    """FastAPI dependency (tests override it with the fake)."""
    return build_embedding_provider(get_settings())
