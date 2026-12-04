from collections.abc import Iterator
from pathlib import Path

from openai import OpenAI
from openai.types.chat import ChatCompletionMessageParam

from app.config import Settings
from app.rag.retrieve import Hit

PROMPT_VERSION = "answer_v1"
_PROMPT_DIR = Path(__file__).resolve().parent.parent / "prompts"
NO_ANSWER = "I don't know based on Sid's documents."


def build_messages(
    question: str, hits: list[Hit], contact_email: str
) -> list[ChatCompletionMessageParam]:
    system = (_PROMPT_DIR / f"{PROMPT_VERSION}.txt").read_text(encoding="utf-8")
    system = system.replace("{contact_email}", contact_email)
    # Each chunk is fenced and labeled with its source id so the model can cite it,
    # and so injected text inside a chunk is visibly "data", not part of the rules.
    context = "\n".join(
        f'<context source="{h.source}" section="{h.heading}">\n{h.text}\n</context>' for h in hits
    )
    user = f"{context}\n\nQuestion: {question}"
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def stream_answer(
    client: OpenAI, s: Settings, question: str, hits: list[Hit], contact_email: str
) -> Iterator[str]:
    if not hits:
        yield NO_ANSWER
        return
    stream = client.chat.completions.create(
        model=s.llm_model,
        messages=build_messages(question, hits, contact_email),
        stream=True,
        temperature=0.2,
    )
    for event in stream:
        if event.choices and event.choices[0].delta.content:
            yield event.choices[0].delta.content
