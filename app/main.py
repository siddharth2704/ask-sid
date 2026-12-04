from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import router
from app.rag import service


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    service.warmup()
    yield


app = FastAPI(title="Ask Sid", lifespan=lifespan)
app.include_router(router)
