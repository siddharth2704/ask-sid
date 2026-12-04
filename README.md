# Ask Sid

A public RAG chatbot that answers questions about my work, projects and publications
from my own documents. It cites the source document and says "I don't know" for
anything outside the corpus. Built to run at ₹0/month.

**Live:** https://ask-sid.onrender.com (free tier: the first request after idle can take 30-60 s)

## Status

Phase 0 (skeleton and pipeline) is done: a FastAPI app with `/health` and a `/chat`
echo endpoint, deployed automatically on every push to `main`. RAG, the LLM harness
and guardrails come next.

## How it ships

```
PR        -> CI: Ruff, mypy, pytest, Docker build
push main -> test -> build image -> push to GHCR (tagged with commit SHA)
          -> call Render deploy hook -> smoke test (/health must report the new SHA)
          -> on failure, redeploy the previous SHA
```

## Develop

```
uv sync
uv run uvicorn app.main:app --reload
uv run pytest -q
```
