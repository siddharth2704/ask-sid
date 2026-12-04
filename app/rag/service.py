"""Glue between the API and the RAG pieces. Clients are created once per process."""

from collections.abc import Iterator
from functools import lru_cache

from openai import OpenAI
from qdrant_client import QdrantClient

from app.config import get_settings
from app.rag.answer import stream_answer
from app.rag.embed import sparse_model
from app.rag.retrieve import Hit, retrieve
from app.rag.store import get_client


@lru_cache(maxsize=1)
def _qdrant() -> QdrantClient:
    return get_client(get_settings())


@lru_cache(maxsize=1)
def _llm() -> OpenAI:
    s = get_settings()
    return OpenAI(base_url=s.llm_base_url, api_key=s.llm_api_key, timeout=30.0, max_retries=1)


def warmup() -> None:
    """Load the local BM25 model at startup so the first question is not slow."""
    sparse_model()  # load the small local BM25 model; dense embeddings are a remote call


def find_context(question: str) -> list[Hit]:
    s = get_settings()
    return retrieve(_qdrant(), s, question, k=5)


def generate(question: str, hits: list[Hit]) -> Iterator[str]:
    s = get_settings()
    return stream_answer(_llm(), s, question, hits, s.contact_email)
