import json
import logging
import os
from collections.abc import Iterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.rag import service, smalltalk
from app.rag.answer import cited_sources

router = APIRouter()
log = logging.getLogger("ask_sid")


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": os.environ.get("GIT_SHA", "dev")}


def _sse(data: object, event: str | None = None) -> str:
    # JSON-encode the payload: a raw token may contain newlines, which would break SSE framing.
    head = f"event: {event}\n" if event else ""
    return f"{head}data: {json.dumps(data)}\n\n"


def _events(question: str) -> Iterator[str]:
    canned = smalltalk.reply_for(question)
    if canned is not None:
        # Greeting / "what can you do?": same event shape as a RAG answer, no sources.
        yield _sse(canned)
        yield _sse([], event="sources")
        yield _sse("[DONE]", event="done")
        return
    stage = "retrieve"
    try:
        hits = service.find_context(question)
        stage = "generate"
        parts: list[str] = []
        for token in service.generate(question, hits):
            parts.append(token)
            yield _sse(token)
        yield _sse(cited_sources("".join(parts), hits), event="sources")
        yield _sse("[DONE]", event="done")
    except Exception as exc:
        # Full details go to the server log only. The client gets a generic message plus the
        # failing stage and exception class name: enough to debug, never a value or secret.
        log.exception("chat failed during %s", stage)
        yield _sse(
            {
                "message": "Sorry, something went wrong. Please try again.",
                "stage": stage,
                "type": type(exc).__name__,
                # HTTP status from Qdrant/OpenAI-style errors (a number, never a secret).
                "status": getattr(exc, "status_code", None),
            },
            event="error",
        )


@router.post("/chat")
def chat(req: ChatRequest) -> StreamingResponse:
    return StreamingResponse(_events(req.message), media_type="text/event-stream")
