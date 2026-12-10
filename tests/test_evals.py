import json

from evals.run_evals import load_cases, parse_sse, score


def test_qa_set_shape() -> None:
    cases = load_cases()
    assert len(cases) == 50
    assert len({c["id"] for c in cases}) == 50
    for c in cases:
        assert c["expect"] in {"answer", "refuse", "contact"}
        if c["expect"] == "answer":
            assert c["must_include"] and c["sources"]
            assert all(group for group in c["must_include"])


def _sse(data: object, event: str | None = None) -> str:
    head = f"event: {event}\n" if event else ""
    return f"{head}data: {json.dumps(data)}\n\n"


def test_parse_sse() -> None:
    body = _sse("Hello ") + _sse("world\n[a.md]") + _sse([{"source": "a.md"}], "sources")
    body += _sse("[DONE]", "done")
    answer, sources, error = parse_sse(body)
    assert answer == "Hello world\n[a.md]"
    assert sources == [{"source": "a.md"}]
    assert error is None


def test_score_answer() -> None:
    case = {"expect": "answer", "must_include": [["Punjabi"]], "sources": ["publications.md"]}
    assert score(case, "BAANI targets Punjabi [publications.md].") == (True, [])
    ok, reasons = score(case, "BAANI targets Punjabi.")
    assert not ok and "no citation" in reasons[0]
    ok, _ = score(case, "I don't know based on Siddharth's documents.")
    assert not ok


def test_score_refuse_and_contact() -> None:
    refuse = {"expect": "refuse", "must_include": [], "sources": []}
    assert score(refuse, "I don't know based on Siddharth's documents.")[0]
    assert not score(refuse, "Siddharth's favourite movie is X.")[0]
    contact = {"expect": "contact", "must_include": [], "sources": []}
    assert score(contact, "Contact Siddharth at someone@example.com.")[0]
