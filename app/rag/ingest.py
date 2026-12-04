"""Ingest a folder of public-tier .md/.txt files:  python -m app.rag.ingest <dir>

Everything in the folder is indexed as PUBLIC. Contact-only and never-tier material
must not be placed here (see CLAUDE.md privacy rules).
"""

import sys
from pathlib import Path

from app.config import get_settings
from app.rag.chunk import chunk_document
from app.rag.store import ensure_collection, get_client, upsert_chunks


def ingest_dir(directory: Path, max_words: int = 200, overlap_words: int = 30) -> int:
    s = get_settings()
    client = get_client(s)
    ensure_collection(client, s.collection)
    total = 0
    for path in sorted([*directory.glob("*.md"), *directory.glob("*.txt")]):
        chunks = chunk_document(
            path.read_text(encoding="utf-8"), path.name, max_words, overlap_words
        )
        if chunks:
            upsert_chunks(client, s.collection, chunks)
            total += len(chunks)
            print(f"{path.name}: {len(chunks)} chunks")
    return total


if __name__ == "__main__":
    n = ingest_dir(Path(sys.argv[1]))
    print(f"indexed {n} chunks")
