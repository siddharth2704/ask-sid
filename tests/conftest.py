import hashlib
import math

import pytest

from app.config import get_settings


def fake_dense(texts: list[str]) -> list[list[float]]:
    """Deterministic stand-in for the hosted embeddings API: hashed bag-of-words, unit length."""
    dim = get_settings().embed_dim
    out = []
    for t in texts:
        v = [0.0] * dim
        for w in t.lower().split():
            v[int.from_bytes(hashlib.sha256(w.encode()).digest()[:4], "big") % dim] += 1.0
        norm = math.sqrt(sum(x * x for x in v)) or 1.0
        out.append([x / norm for x in v])
    return out


@pytest.fixture
def fake_embeddings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.rag.store.embed_dense", fake_dense)
    monkeypatch.setattr("app.rag.retrieve.embed_query_dense", lambda q: fake_dense([q])[0])
