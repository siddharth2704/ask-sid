import hashlib

from qdrant_client import QdrantClient, models

from app.config import Settings, get_settings
from app.rag.chunk import Chunk
from app.rag.embed import embed_dense, embed_sparse

PUBLIC_TIER = "public"


def get_client(s: Settings) -> QdrantClient:
    if s.qdrant_url:
        return QdrantClient(url=s.qdrant_url, api_key=s.qdrant_api_key)
    return QdrantClient(path=s.qdrant_path)


def ensure_collection(client: QdrantClient, name: str) -> None:
    if not client.collection_exists(name):
        client.create_collection(
            name,
            vectors_config={
                "dense": models.VectorParams(
                    size=get_settings().embed_dim, distance=models.Distance.COSINE
                )
            },
            sparse_vectors_config={"bm25": models.SparseVectorParams(modifier=models.Modifier.IDF)},
        )
    # The privacy filter (tier == "public") runs on every query. Qdrant Cloud can reject
    # filters on unindexed fields, so index it. Idempotent: safe to repeat on each ingest.
    client.create_payload_index(name, "tier", models.PayloadSchemaType.KEYWORD)


def upsert_chunks(client: QdrantClient, name: str, chunks: list[Chunk]) -> None:
    texts = [c.text for c in chunks]
    dense, sparse = embed_dense(texts), embed_sparse(texts)
    points = [
        models.PointStruct(
            # Deterministic id: re-ingesting the same file overwrites, never duplicates.
            id=_point_id(c),
            vector={"dense": d, "bm25": sp},
            payload={"text": c.text, "source": c.source, "heading": c.heading, "tier": PUBLIC_TIER},
        )
        for c, d, sp in zip(chunks, dense, sparse, strict=True)
    ]
    client.upsert(name, points)


def _point_id(c: Chunk) -> int:
    # Stable across runs (unlike hash()), so re-ingesting overwrites instead of duplicating.
    digest = hashlib.sha256(f"{c.source}:{c.index}".encode()).digest()
    return int.from_bytes(digest[:8], "big") >> 1
