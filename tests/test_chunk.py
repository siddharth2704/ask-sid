import pytest

from app.rag.chunk import chunk_document


def test_chunks_carry_source_and_heading() -> None:
    chunks = chunk_document("# Title\n\n## Skills\n\nPython and SQL.", "cv.md")
    assert len(chunks) == 1
    assert chunks[0].source == "cv.md"
    assert chunks[0].heading == "Skills"
    assert chunks[0].text == "Python and SQL."


def test_long_section_splits_with_overlap() -> None:
    body = " ".join(f"w{i}" for i in range(100))
    chunks = chunk_document(f"## A\n\n{body}", "a.md", max_words=40, overlap_words=10)
    assert len(chunks) == 3
    assert chunks[0].text.split()[-10:] == chunks[1].text.split()[:10]
    assert all(c.heading == "A" for c in chunks)


def test_chunks_never_cross_sections() -> None:
    chunks = chunk_document("## A\n\nalpha\n\n## B\n\nbeta", "x.md")
    assert [(c.heading, c.text) for c in chunks] == [("A", "alpha"), ("B", "beta")]


def test_rejects_overlap_not_smaller_than_size() -> None:
    with pytest.raises(ValueError):
        chunk_document("text", "x.md", max_words=10, overlap_words=10)
