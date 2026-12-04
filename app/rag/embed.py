"""Dense (meaning) embeddings via a hosted API; sparse (keyword/BM25) embeddings locally.

The dense model used to run in-process (bge-small), but that cost ~130 MB and the service
was OOM-killed on Render's 512 MB free tier. BM25 is tiny, so it stays local.
"""

from functools import lru_cache

from fastembed import SparseTextEmbedding
from openai import OpenAI
from qdrant_client import models

from app.config import get_settings

_BATCH = 50  # keep each embeddings request comfortably under provider limits


@lru_cache(maxsize=1)
def sparse_model() -> SparseTextEmbedding:
    return SparseTextEmbedding("Qdrant/bm25")


@lru_cache(maxsize=1)
def _client() -> OpenAI:
    s = get_settings()
    return OpenAI(base_url=s.embed_base_url, api_key=s.embed_api_key, timeout=20.0, max_retries=2)


def embed_dense(texts: list[str]) -> list[list[float]]:
    s = get_settings()
    out: list[list[float]] = []
    for i in range(0, len(texts), _BATCH):
        resp = _client().embeddings.create(
            model=s.embed_model, input=texts[i : i + _BATCH], dimensions=s.embed_dim
        )
        out.extend(d.embedding for d in resp.data)
    return out


def embed_query_dense(query: str) -> list[float]:
    return embed_dense([query])[0]


def embed_sparse(texts: list[str]) -> list[models.SparseVector]:
    return [
        models.SparseVector(indices=e.indices.tolist(), values=e.values.tolist())
        for e in sparse_model().embed(texts)
    ]
