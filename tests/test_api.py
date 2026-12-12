import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.rag import service
from app.rag.retrieve import Hit

client = TestClient(app)  # no `with`: lifespan (model warmup) is not run in tests

HIT = Hit("Built a vocoder.", "projects.md", "Voice", 1.0)


def _events(text: str) -> list[tuple[str, object]]:
    out = []
    for block in text.strip().split("\n\n"):
        lines = block.split("\n")
        event = next((ln[7:] for ln in lines if ln.startswith("event: ")), "message")
        data = json.loads(next(ln[6:] for ln in lines if ln.startswith("data: ")))
        out.append((event, data))
    return out


def test_health() -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert "version" in r.json()


def test_chat_streams_tokens_then_sources_then_done(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "find_context", lambda q: [HIT])
    monkeypatch.setattr(
        service, "generate", lambda q, h: iter(["Built ", "a\nvocoder [projects.md]"])
    )
    r = client.post("/chat", json={"message": "what did sid build?"})
    assert r.headers["content-type"].startswith("text/event-stream")
    events = _events(r.text)
    assert events[0] == ("message", "Built ")
    assert events[1] == ("message", "a\nvocoder [projects.md]")  # newline survives framing
    assert events[2] == ("sources", [{"source": "projects.md", "section": "Voice"}])
    assert events[3] == ("done", "[DONE]")


def test_chat_hides_internal_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(q: str) -> list[Hit]:
        raise RuntimeError("qdrant password leaked here")

    monkeypatch.setattr(service, "find_context", boom)
    r = client.post("/chat", json={"message": "what did sid build?"})
    assert "leaked" not in r.text
    event, data = _events(r.text)[0]
    assert event == "error"
    assert isinstance(data, dict) and data["stage"] == "retrieve"


def test_chat_rejects_empty_message() -> None:
    assert client.post("/chat", json={"message": ""}).status_code == 422


def test_error_event_names_stage_and_exception_type_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "find_context", lambda q: [HIT])

    def boom(q: str, h: list[Hit]) -> list[str]:
        raise KeyError("sk-secret-value")

    monkeypatch.setattr(service, "generate", boom)
    r = client.post("/chat", json={"message": "what did sid build?"})
    event, data = _events(r.text)[0]
    assert event == "error"
    assert isinstance(data, dict)
    assert (data["stage"], data["type"]) == ("generate", "KeyError")
    assert "sk-secret-value" not in r.text


def test_error_event_includes_http_status_when_available(monkeypatch: pytest.MonkeyPatch) -> None:
    class HttpError(Exception):
        status_code = 403

    def boom(q: str) -> list[Hit]:
        raise HttpError("forbidden: key=abc123")

    monkeypatch.setattr(service, "find_context", boom)
    r = client.post("/chat", json={"message": "what did sid build?"})
    data = _events(r.text)[0][1]
    assert isinstance(data, dict)
    assert data["status"] == 403
    assert "abc123" not in r.text


def test_ui_is_served_at_root_without_shadowing_the_api() -> None:
    page = client.get("/")
    assert page.status_code == 200
    assert page.headers["content-type"].startswith("text/html")
    assert "Ask Sid" in page.text
    assert client.get("/health").json()["status"] == "ok"  # API routes still win over the mount
    assert client.get("/docs").status_code == 200


def test_greeting_is_answered_without_retrieval_or_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_: object) -> list[Hit]:
        raise AssertionError("greetings must not hit Qdrant or the LLM")

    monkeypatch.setattr(service, "find_context", boom)
    monkeypatch.setattr(service, "generate", boom)
    events = _events(client.post("/chat", json={"message": "Hi!"}).text)
    assert events[0][0] == "message" and str(events[0][1]).startswith("Hi! I'm Ask Sid")
    assert "Publications" in str(events[0][1])
    assert events[1:] == [("sources", []), ("done", "[DONE]")]


def test_refusal_cites_no_sources_even_when_chunks_were_retrieved(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service, "find_context", lambda q: [HIT])
    monkeypatch.setattr(service, "generate", lambda q, h: iter(["I don't know based on it."]))
    events = _events(client.post("/chat", json={"message": "capital of France?"}).text)
    assert ("sources", []) in events


def test_only_cited_sources_are_returned(monkeypatch: pytest.MonkeyPatch) -> None:
    other = Hit("Knows SQL.", "skills.md", "Tools", 0.9)
    monkeypatch.setattr(service, "find_context", lambda q: [other, HIT, HIT])
    monkeypatch.setattr(service, "generate", lambda q, h: iter(["Vocoder [projects.md]"]))
    events = _events(client.post("/chat", json={"message": "voice?"}).text)
    assert ("sources", [{"source": "projects.md", "section": "Voice"}]) in events
