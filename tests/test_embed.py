from types import SimpleNamespace

import pytest

from app.rag import embed


def test_embed_dense_batches_and_passes_dimension(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[int, int]] = []

    def create(model: str, input: list[str], dimensions: int) -> SimpleNamespace:
        calls.append((len(input), dimensions))
        return SimpleNamespace(data=[SimpleNamespace(embedding=[0.0] * dimensions) for _ in input])

    fake = SimpleNamespace(embeddings=SimpleNamespace(create=create))
    monkeypatch.setattr(embed, "_client", lambda: fake)

    out = embed.embed_dense([f"t{i}" for i in range(120)])

    assert len(out) == 120
    assert [n for n, _ in calls] == [50, 50, 20]
    assert all(d == 768 for _, d in calls)
