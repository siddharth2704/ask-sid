"""Check the Qdrant setup and print Qdrant's own error text:  python -m app.rag.diagnose

Run it with the same QDRANT_* variables the service uses. It prints no secrets: only
whether things exist, vector sizes, indexed fields, and Qdrant's error message.
"""

from qdrant_client import models
from qdrant_client.http.exceptions import UnexpectedResponse

from app.config import get_settings
from app.rag.store import PUBLIC_TIER, get_client


def main() -> None:
    s = get_settings()
    print(f"collection setting : {s.collection!r}")
    print(f"expected dense dim : {s.embed_dim}")
    client = get_client(s)
    if not client.collection_exists(s.collection):
        print("RESULT: collection does NOT exist (wrong QDRANT_COLLECTION, or not ingested)")
        return
    info = client.get_collection(s.collection)
    vectors = info.config.params.vectors
    dims = {k: v.size for k, v in vectors.items()} if isinstance(vectors, dict) else vectors
    print(f"points             : {info.points_count}")
    print(f"dense vector sizes : {dims}")
    print(f"sparse vectors     : {list((info.config.params.sparse_vectors or {}).keys())}")
    print(f"indexed fields     : {list(info.payload_schema.keys())}")
    flt = models.Filter(
        must=[models.FieldCondition(key="tier", match=models.MatchValue(value=PUBLIC_TIER))]
    )
    try:
        client.query_points(
            s.collection,
            query=[0.1] * s.embed_dim,
            using="dense",
            query_filter=flt,
            limit=1,
        )
        print("RESULT: dense + filter query OK")
    except UnexpectedResponse as e:
        print(f"RESULT: Qdrant rejected the query: HTTP {e.status_code}")
        print(f"        {e.content.decode(errors='replace')[:500]}")


if __name__ == "__main__":
    main()
