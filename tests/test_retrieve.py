from pathlib import Path

import pytest
from qdrant_client import QdrantClient, models

from app.config import Settings
from app.rag.chunk import chunk_document
from app.rag.retrieve import retrieve
from app.rag.store import PUBLIC_TIER, ensure_collection, get_client, upsert_chunks


@pytest.fixture(autouse=True)
def _use_fake_embeddings(fake_embeddings: None) -> None:
    pass


def _setup(tmp_path: Path) -> tuple[Settings, QdrantClient]:
    s = Settings(
        qdrant_url=None, qdrant_path=str(tmp_path / "q"), collection="test", min_relevance=0.0
    )
    client = get_client(s)
    ensure_collection(client, s.collection)
    docs = {
        "projects.md": "## Voice\n\nBuilt a voice cloning toolkit with a neural vocoder.",
        "skills.md": "## Tools\n\nWorks in Python, SQL, Docker and FastAPI.",
    }
    for name, text in docs.items():
        upsert_chunks(client, s.collection, chunk_document(text, name))
    return s, client


def test_retrieves_relevant_chunk_with_citation_metadata(tmp_path: Path) -> None:
    s, client = _setup(tmp_path)
    hits = retrieve(client, s, "vocoder voice cloning", k=1)
    assert hits[0].source == "projects.md"
    assert hits[0].heading == "Voice"


def test_reingest_overwrites_instead_of_duplicating(tmp_path: Path) -> None:
    s, client = _setup(tmp_path)
    upsert_chunks(client, s.collection, chunk_document("## Tools\n\nWorks in Python.", "skills.md"))
    assert client.count(s.collection).count == 2


def test_only_public_tier_is_returned(tmp_path: Path) -> None:
    s, client = _setup(tmp_path)

    # Simulate a stray non-public point: retrieval must never surface it.
    client.set_payload(
        s.collection,
        {"tier": "contact"},
        points=models.Filter(
            must=[models.FieldCondition(key="source", match=models.MatchValue(value="skills.md"))]
        ),
    )
    hits = retrieve(client, s, "Python SQL Docker", k=5)
    assert all(h.source != "skills.md" for h in hits)
    assert PUBLIC_TIER == "public"


def test_off_topic_question_returns_no_hits(tmp_path: Path) -> None:
    s, client = _setup(tmp_path)
    strict = Settings(
        qdrant_url=None, qdrant_path=s.qdrant_path, collection="test", min_relevance=0.3
    )
    assert retrieve(client, strict, "quantum chromodynamics lattice gauge", k=5) == []
    assert retrieve(client, strict, "vocoder voice cloning neural", k=5) != []
