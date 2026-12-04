# syntax=docker/dockerfile:1
FROM python:3.12-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:0.5 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
# Dependencies first so this layer is cached until the lockfile changes.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --frozen --no-dev --no-install-project

# Bake the small local BM25 model into the image (Render disk is ephemeral, so otherwise
# every deploy and wake-up would re-download it). Dense embeddings are a hosted API call.
ENV FASTEMBED_CACHE_PATH=/models
RUN /app/.venv/bin/python -c "from fastembed import SparseTextEmbedding; SparseTextEmbedding('Qdrant/bm25')"


FROM python:3.12-slim
ARG GIT_SHA=dev
RUN useradd --system --uid 10001 app
WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder --chown=app /models /models
COPY app ./app
COPY web ./web
# Render injects PORT; default to 8000 for local runs.
ENV FASTEMBED_CACHE_PATH=/models PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PORT=8000 GIT_SHA=$GIT_SHA
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s \
    CMD python -c "import os,urllib.request as u; u.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/health', timeout=2)"
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port $PORT"]
