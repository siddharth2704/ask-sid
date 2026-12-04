from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.rag import service

# Works both from the repo root and inside the image (/app/app/main.py -> /app/web).
WEB_DIR = Path(__file__).resolve().parents[1] / "web"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    service.warmup()
    yield


app = FastAPI(title="Ask Sid", lifespan=lifespan)
app.include_router(router)
# Mounted last: it is a catch-all for "/", so API routes and /docs must be registered first.
app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
