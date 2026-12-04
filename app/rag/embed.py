"""Dense (meaning) and sparse (keyword/BM25) embeddings, loaded lazily.

Lazy loading keeps app startup fast and lets tests that don't need models skip them.
"""

from functools import lru_cache

from fastembed import SparseTextEmbedding, TextEmbedding
from qdrant_client import models

from app.config import get_settings

DENSE_DIM = 384  # bge-small-en-v1.5


@lru_cache(maxsize=1)
def _dense() -> TextEmbedding:
    return TextEmbedding(get_settings().embed_model)


@lru_cache(maxsize=1)
def _sparse() -> SparseTextEmbedding:
    return SparseTextEmbedding("Qdrant/bm25")


def embed_dense(texts: list[str]) -> list[list[float]]:
    return [v.tolist() for v in _dense().embed(texts)]


def embed_sparse(texts: list[str]) -> list[models.SparseVector]:
    return [
        models.SparseVector(indices=e.indices.tolist(), values=e.values.tolist())
        for e in _sparse().embed(texts)
    ]


def embed_query_dense(query: str) -> list[float]:
    # bge models are trained to expect a query-specific prefix on questions.
    vector: list[float] = next(iter(_dense().query_embed(query))).tolist()
    return vector
