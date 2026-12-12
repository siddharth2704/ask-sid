from dataclasses import dataclass

from qdrant_client import QdrantClient, models

from app.config import Settings
from app.rag.embed import embed_query_dense, embed_sparse
from app.rag.store import PUBLIC_TIER


@dataclass(frozen=True)
class Hit:
    text: str
    source: str
    heading: str
    score: float


def retrieve(client: QdrantClient, s: Settings, query: str, k: int = 5) -> list[Hit]:
    # Privacy boundary: every query is filtered to the public tier, no exceptions.
    only_public = models.Filter(
        must=[models.FieldCondition(key="tier", match=models.MatchValue(value=PUBLIC_TIER))]
    )
    # Hybrid search: dense finds meaning, BM25 finds exact terms (names, acronyms);
    # Reciprocal Rank Fusion merges the two ranked lists.
    dense = embed_query_dense(query)
    # Relevance gate. RRF scores are rank-based (not comparable across queries), so judge
    # relevance by the best raw cosine similarity of the dense search instead.
    best = client.query_points(
        s.collection, query=dense, using="dense", limit=1, query_filter=only_public
    ).points
    if not best or best[0].score < s.min_relevance:
        return []
    res = client.query_points(
        s.collection,
        prefetch=[
            models.Prefetch(query=dense, using="dense", limit=20, filter=only_public),
            models.Prefetch(
                query=embed_sparse([query])[0], using="bm25", limit=20, filter=only_public
            ),
        ],
        query=models.FusionQuery(fusion=models.Fusion.RRF),
        limit=k,
        with_payload=True,
    )
    return [
        Hit(
            text=str(p.payload["text"]),
            source=str(p.payload["source"]),
            heading=str(p.payload["heading"]),
            score=p.score,
        )
        for p in res.points
        if p.payload
    ]
