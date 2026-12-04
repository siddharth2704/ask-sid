import os
from collections.abc import Iterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

router = APIRouter()


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": os.environ.get("GIT_SHA", "dev")}


def _echo_events(message: str) -> Iterator[str]:
    # Phase 0 placeholder: echo the message back as SSE events, word by word.
    for word in message.split():
        yield f"data: {word}\n\n"
    yield "event: done\ndata: [DONE]\n\n"


@router.post("/chat")
def chat(req: ChatRequest) -> StreamingResponse:
    return StreamingResponse(_echo_events(req.message), media_type="text/event-stream")
