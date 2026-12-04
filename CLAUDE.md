# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Current state

Phase 0 skeleton exists: FastAPI `/health` and `/chat` (SSE echo placeholder), multi-stage Dockerfile, `deploy/` compose + Caddyfile, CI/deploy workflows. The sections below summarize the full plan (`Personal Ask Sid Chatbot Project Plan.docx`, gitignored, local only). Python is managed with `uv` (the Windows `python` is only the Store stub); Docker is not installed locally, so image builds are verified in CI.

## Commands

```
uv sync                                  # install deps (incl. dev group)
uv run uvicorn app.main:app --reload     # run locally on :8000
uv run ruff check . && uv run ruff format --check .
uv run mypy                              # strict, covers app/ and tests/
uv run pytest -q                         # all tests
uv run pytest tests/test_api.py::test_health   # single test
```

Deploy needs GitHub secrets `VM_HOST`, `VM_USER`, `VM_SSH_KEY`; the VM holds `~/ask-sid/.env` (see `.env.example`). Deploy records the live tag in `~/ask-sid/.current_tag` for rollback.

## Project

"Ask Sid": a public RAG chatbot answering questions about the owner's work, projects and publications from their own documents, at ₹0/month. Answers must cite the source document and say "I don't know" for anything outside the corpus. Also a learning vehicle for the production LLM stack.

Key decisions already made (don't re-litigate without asking):
- **RAG, not fine-tuning.**
- **Docker Compose first**; k3s/Kubernetes is only a stretch goal.
- **Production LLM and vLLM learning track are separate.** Production uses free APIs (Groq first, Gemini backup, llama.cpp 1–3B GGUF on the VM CPU as last resort), all behind one OpenAI-compatible interface; switching to local vLLM (RTX 3060 Ti, 8 GB, via WSL2 — vLLM doesn't run natively on Windows) must be a single env var change.
- Don't use Hugging Face Spaces as the main host (free tier unreliable). Target host is Oracle Always Free A1 (**ARM64**, 2 OCPU/12 GB), so images must be multi-arch (amd64 + arm64).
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
deploy/        docker-compose.yml, Caddyfile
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
- `deploy.yml` (main): build amd64+arm64 → push `ghcr.io/siddharth2704/ask-sid:<sha>` and `latest` → SSH to VM `docker compose pull && docker compose up -d` → smoke test `/health` plus one canned question → on failure roll back to previous SHA tag.

## Success criteria / phase gates

≥90% on the 50-question eval, 0 leaks on the 30-prompt red-team set, p95 TTFT < 2 s. Phases 0–3 (skeleton → RAG → harness → guardrails) are the product; don't start a phase before the previous exit gate passes, and launch before touching Phase 4+ (vLLM lab, observability hardening, k3s/agents). Out of scope for v1: fine-tuning, user accounts, voice, multi-node Kubernetes.
