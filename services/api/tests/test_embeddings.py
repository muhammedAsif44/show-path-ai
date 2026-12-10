import math
import os

import pytest

from showpath_api.knowledge.embeddings import FakeEmbeddingProvider, FastEmbedProvider
from showpath_api.models.knowledge import EMBEDDING_DIM


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


async def test_fake_provider_gives_unit_vectors_of_the_right_size() -> None:
    fake = FakeEmbeddingProvider()
    [vector] = await fake.embed_documents(["Create an invoice"])
    assert len(vector) == EMBEDDING_DIM
    assert math.isclose(math.sqrt(sum(v * v for v in vector)), 1.0)


async def test_fake_provider_same_words_are_closer() -> None:
    fake = FakeEmbeddingProvider()
    q = await fake.embed_query("create invoice")
    near, far = await fake.embed_documents(["How to create an invoice", "Delete your account"])
    assert cosine(q, near) > cosine(q, far)


@pytest.mark.skipif(
    os.environ.get("RUN_MODEL_TESTS") != "1",
    reason="downloads the real model (about 67 MB); run with RUN_MODEL_TESTS=1",
)
async def test_real_model_finds_meaning_without_shared_words() -> None:
    model = FastEmbedProvider("BAAI/bge-small-en-v1.5")
    q = await model.embed_query("How do I bill a customer?")
    invoice, account = await model.embed_documents(
        [
            "Create an invoice: open Sales and click New Invoice.",
            "Delete your user account in Settings.",
        ]
    )
    assert len(q) == EMBEDDING_DIM
    assert cosine(q, invoice) > cosine(q, account)
