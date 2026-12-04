# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Current state

Phase 0 skeleton exists: FastAPI `/health` and `/chat` (SSE echo placeholder), multi-stage Dockerfile, `deploy/` local-dev compose, CI/deploy workflows. The sections below summarize the full plan (`Personal Ask Sid Chatbot Project Plan.docx`, gitignored, local only). Python is managed with `uv` (the Windows `python` is only the Store stub); Docker is not installed locally, so image builds are verified in CI.

## Commands

```
uv sync                                  # install deps (incl. dev group)
uv run uvicorn app.main:app --reload     # run locally on :8000
uv run ruff check . && uv run ruff format --check .
uv run mypy                              # strict, covers app/ and tests/
uv run pytest -q                         # all tests
uv run pytest tests/test_api.py::test_health   # single test
```

Production runs on Render (free web service, image-backed, pulls the public GHCR image). Deploy needs secret `RENDER_DEPLOY_HOOK` (the hook URL including `?key=`) and repo variable `RENDER_URL`. `/health` returns the baked-in `GIT_SHA`; the smoke test waits for it to match the deployed commit.

## Project

"Ask Sid": a public RAG chatbot answering questions about the owner's work, projects and publications from their own documents, at ₹0/month. Answers must cite the source document and say "I don't know" for anything outside the corpus. Also a learning vehicle for the production LLM stack.

Key decisions already made (don't re-litigate without asking):
- **RAG, not fine-tuning.**
- **Docker first** (compose for local dev only; Render runs the container in prod); k3s/Kubernetes is only a stretch goal.
- **Production LLM and vLLM learning track are separate.** Production uses free APIs (Groq first, Gemini backup, llama.cpp 1–3B GGUF on the VM CPU as last resort), all behind one OpenAI-compatible interface; switching to local vLLM (RTX 3060 Ti, 8 GB, via WSL2 — vLLM doesn't run natively on Windows) must be a single env var change.
- Host changed from Oracle (needs a credit card, which the owner lacks) to **Render free tier** (amd64 only, no multi-arch needed; 512 MB RAM; sleeps after ~15 min idle, so cold starts hurt TTFT; no room for local Qdrant/llama.cpp, so use Qdrant Cloud free and drop the llama.cpp fallback or run it elsewhere). Hugging Face Spaces is still not the main host.
- Hand-write the harness/guardrails first, then consider LiteLLM/NeMo.

## Planned architecture

FastAPI (async, SSE streaming) backend; request path: edge checks → input guards → retrieval → generation → output guards → streamed answer. Planned layout:

```
app/api/       FastAPI routes, SSE streaming
app/harness/   providers, router, retries/backoff+jitter, token budgets, semantic cache, fallback chain
app/rag/       ingest, chunk, embed (bge-small-en-v1.5, CPU), retrieve (Qdrant, hybrid + rerank), 
app/guards/    input, output, PII (Presidio + regex), rate limit
app/prompts/   versioned prompt templates
web/           static chat UI
evals/         qa.jsonl (50 Qs), redteam.jsonl (30 prompts), run_evals.py
vllm-lab/      serve configs, benchmark scripts, results.md
deploy/        docker-compose.yml (local dev)
.github/workflows/ci.yml (PR) and deploy.yml (push to main)
```

Fallback order: Groq → Gemini → llama.cpp on VM. Qdrant payload filters enforce privacy tiers. Observability via Langfuse + structured JSON logs.

## Privacy rules (hard constraints)

- Everything indexed is treated as public; the upload policy is the real security boundary, not guardrails.
- **Public tier** (resume, publications, project write-ups, skills): indexed in the public collection; retrieval must filter to that collection only.
- **Contact-only** (phone, address, salary, notice period): not indexed; bot replies "Contact Sid at <email>".
- **Never** (ID numbers, financial, health, family, employer-confidential data such as internal Belvilla workbooks/metrics/homeowner data): never enter any part of the pipeline.
- The raw corpus lives in a separate private store and **never in git**. Secrets live only in GitHub Secrets and the VM's `.env`, never in images.
- Retrieved chunks are wrapped in delimiters and labeled as data in the prompt (prompt-injection defense).

## CI/CD plan

- `ci.yml` (PR): Ruff + mypy, unit tests with the LLM mocked, eval gate (QA + red-team against Groq; fails below threshold), Docker build without push.
- `deploy.yml` (main): test → build amd64 → push `ghcr.io/siddharth2704/ask-sid:<sha>` and `latest` → POST Render deploy hook with `imgURL=<image>:<sha>` → smoke test (`/health` version == sha, plus a canned `/chat`) → on failure redeploy `github.event.before` SHA.

## Success criteria / phase gates

≥90% on the 50-question eval, 0 leaks on the 30-prompt red-team set, p95 TTFT < 2 s. Phases 0–3 (skeleton → RAG → harness → guardrails) are the product; don't start a phase before the previous exit gate passes, and launch before touching Phase 4+ (vLLM lab, observability hardening, k3s/agents). Out of scope for v1: fine-tuning, user accounts, voice, multi-node Kubernetes.
