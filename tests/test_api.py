from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health() -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert "version" in r.json()


def test_chat_echoes_as_sse() -> None:
    r = client.post("/chat", json={"message": "hello sid"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    assert "data: hello\n\n" in r.text
    assert "data: sid\n\n" in r.text
    assert r.text.endswith("data: [DONE]\n\n")


def test_chat_rejects_empty_message() -> None:
    assert client.post("/chat", json={"message": ""}).status_code == 422
