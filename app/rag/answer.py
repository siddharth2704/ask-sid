from collections.abc import Iterator
from pathlib import Path

from openai import OpenAI
from openai.types.chat import ChatCompletionMessageParam

from app.config import Settings
from app.rag.retrieve import Hit

PROMPT_VERSION = "answer_v2"
_PROMPT_DIR = Path(__file__).resolve().parent.parent / "prompts"
NO_ANSWER = "I don't know based on Siddharth's documents."

# gpt-oss models cite with full-width brackets (U+3010/U+3011) and put narrow no-break
# spaces or non-breaking hyphens inside names ("Power BI", "Hi-Tech"). Map them per
# character so the fix holds even when a bracket arrives in its own streamed token.
_NORMALIZE = str.maketrans(
    {"\u3010": "[", "\u3011": "]", "\u202f": " ", "\u00a0": " ", "\u2011": "-"}
)


def normalize(text: str) -> str:
    return text.translate(_NORMALIZE)


def cited_sources(answer: str, hits: list[Hit]) -> list[dict[str, str]]:
    """Sources the answer actually cites as [file.md], de-duplicated, in retrieval order.

    A refusal cites nothing, so it gets no sources.
    """
    seen: dict[str, dict[str, str]] = {}
    for h in hits:
        if f"[{h.source}" in answer and h.source not in seen:
            seen[h.source] = {"source": h.source, "section": h.heading}
    return list(seen.values())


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
            yield normalize(event.choices[0].delta.content)
