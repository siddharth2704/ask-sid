"""Split documents into overlapping, heading-aware chunks.

Size is measured in words (a cheap proxy for tokens, roughly 1 token = 0.75 word).
"""

import re
from dataclasses import dataclass

_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")


@dataclass(frozen=True)
class Chunk:
    text: str
    source: str
    heading: str
    index: int


def chunk_document(
    text: str, source: str, max_words: int = 200, overlap_words: int = 30
) -> list[Chunk]:
    if overlap_words >= max_words:
        raise ValueError("overlap_words must be smaller than max_words")

    # Group paragraphs under their nearest markdown heading, so a chunk never
    # straddles two sections and always knows which section it came from.
    sections: list[tuple[str, list[str]]] = [("", [])]
    for block in re.split(r"\n\s*\n", text.strip()):
        block = block.strip()
        if not block:
            continue
        m = _HEADING.match(block.splitlines()[0])
        if m:
            sections.append((m.group(2).strip(), []))
            block = "\n".join(block.splitlines()[1:]).strip()
            if not block:
                continue
        sections[-1][1].append(block)

    chunks: list[Chunk] = []
    for heading, paragraphs in sections:
        words = " ".join(paragraphs).split()
        start = 0
        while start < len(words):
            piece = words[start : start + max_words]
            chunks.append(Chunk(" ".join(piece), source, heading, len(chunks)))
            if start + max_words >= len(words):
                break
            start += max_words - overlap_words
    return chunks
