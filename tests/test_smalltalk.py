import pytest

from app.rag.smalltalk import CAPABILITIES, GREETING, THANKS, reply_for


@pytest.mark.parametrize(
    "msg",
    ["hi", "Hi!", "  hello  ", "Hey there", "hii", "good morning", "Hello Siddharth!", "namaste"],
)
def test_greetings_get_the_welcome_with_capabilities(msg: str) -> None:
    assert reply_for(msg) == GREETING


@pytest.mark.parametrize("msg", ["What can you do?", "help", "Who are you", "what can I ask you?"])
def test_capability_questions_get_the_capability_list(msg: str) -> None:
    assert reply_for(msg) == CAPABILITIES


def test_thanks() -> None:
    assert reply_for("Thank you!") == THANKS


@pytest.mark.parametrize(
    "msg",
    [
        "hi, where did Siddharth study?",  # greeting plus a real question goes to RAG
        "What papers has Siddharth published?",
        "history of BAANI",  # starts with "hi" but is not a greeting
        "Hey what is NeuroNote",
        "help me understand BAANI",
    ],
)
def test_real_questions_are_not_small_talk(msg: str) -> None:
    assert reply_for(msg) is None


def test_capabilities_mention_every_corpus_area() -> None:
    for area in ["Experience", "Publications", "Projects", "Skills", "Education"]:
        assert area in CAPABILITIES
