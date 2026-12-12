# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Current state

Phase 0 is done and Phase 1 is half done: `/chat` runs the real RAG path (hybrid retrieval over Qdrant Cloud, answer generation via Groq, SSE with a final `sources` event). Phase 1 now has the 50-question eval (`evals/qa.jsonl`, 38 answer / 8 refuse / 4 contact; run with `uv run python -m evals.run_evals --url <server>`). The real corpus lives outside git (gitignored `corpus/`, 6 files) and is ingested into the `public` collection (24 chunks). Baseline eval passes 50/50 locally with prompt `answer_v2` and `--delay 8` (Groq free tier 429s at the default 1 s); history and reasoning in `docs/phase1-rag-eval.md`. Render now uses `QDRANT_COLLECTION=public` and `CONTACT_EMAIL`. A relevance gate (`MIN_RELEVANCE`, default 0.55, best dense cosine; calibrated on the real corpus where answerable questions score >= 0.59 and off-topic ones ~0.44) returns no hits for off-topic questions, so the LLM is not called; it cannot catch in-domain unanswerable questions (they score up to ~0.75), which still rely on the prompt. The `sources` event lists only sources the answer cites as `[file.md]` (none on refusals). The corpus refers to the owner as "Siddharth" (product name stays "Ask Sid"); point ids are `file:chunk_index`, so after removing content from a file, delete and rebuild the collection or stale chunks remain. The full plan is in `Personal Ask Sid Chatbot Project Plan.docx` (gitignored, local only). Python is managed with `uv` (the Windows `python` is only the Store stub; use Python 3.13, since onnxruntime has no cp315 wheels, and onnxruntime segfaults silently on Windows with a VC++ runtime older than ~14.40); Docker is not installed locally, so image builds are verified in CI.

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

Operational notes learned the hard way:
- **Memory:** Render free tier is 512 MB. A local bge-small model got the container OOM-killed, so dense embeddings are a hosted API call (`EMBED_*` vars, Gemini by default, 768 dims). Changing the embedding model or dimension means a new Qdrant collection and a re-ingest.
- **Qdrant Cloud vs local mode:** local mode (used in tests) ignores things the cloud enforces. The privacy filter field `tier` must have a payload index (`ensure_collection` creates it). When `/chat` fails in prod, the SSE error event carries `stage`, exception `type` and HTTP `status` (never values); `uv run --env-file .env python -m app.rag.diagnose` inspects the cluster.
- **Groq models:** `llama-3.3-70b-versatile` is Enterprise-only (404 on free keys); default is `openai/gpt-oss-120b`, overridable with `LLM_MODEL`. Check Groq's model list before choosing.
- **Prod config lives in Render's Environment tab** (`LLM_API_KEY`, `EMBED_API_KEY`, `QDRANT_URL`, `QDRANT_API_KEY`, `QDRANT_COLLECTION`, `CONTACT_EMAIL`), separate from GitHub secrets. Fake sample data is in collection `sample2`; the real corpus will go in `public`.
- **Rollback** redeploys the git tag `last-good`, which only advances after a passing smoke test. The smoke test asks a real question through Qdrant and Groq, so a failing config rolls back instead of going live.
- **Never put keys on the command line or in chat.** The `!` shell has no interactive input, so `read -s` prompts do not work; use `.env` with `uv run --env-file .env`.

## Planned architecture

FastAPI (async, SSE streaming) backend; request path: edge checks → input guards → retrieval → generation → output guards → streamed answer. Planned layout:

```
app/api/       FastAPI routes, SSE streaming
app/harness/   providers, router, retries/backoff+jitter, token budgets, semantic cache, fallback chain
app/rag/       ingest, chunk, embed (dense via hosted OpenAI-compatible API, BM25 local), retrieve (Qdrant hybrid + RRF; reranking not yet), answer, service, diagnose
app/guards/    input, output, PII (Presidio + regex), rate limit
app/prompts/   versioned prompt templates
web/           static chat UI
evals/         qa.jsonl (50 Qs), redteam.jsonl (30 prompts), run_evals.py
vllm-lab/      serve configs, benchmark scripts, results.md
deploy/        docker-compose.yml (local dev)
.github/workflows/ci.yml (PR) and deploy.yml (push to main)
```

Fallback order (target): Groq → Gemini; the llama.cpp-on-VM tier has no host on Render free. Qdrant payload filters enforce privacy tiers. Observability via Langfuse + structured JSON logs.

## Privacy rules (hard constraints)

- Everything indexed is treated as public; the upload policy is the real security boundary, not guardrails.
- **Public tier** (resume, publications, project write-ups, skills): indexed in the public collection; retrieval must filter to that collection only.
- **Contact-only** (phone, address, salary, notice period): not indexed; bot replies "Contact Siddharth at <email>".
- **Never** (ID numbers, financial, health, family, employer-confidential data such as internal Belvilla workbooks/metrics/homeowner data): never enter any part of the pipeline.
- The raw corpus lives in a separate private store and **never in git**. Secrets live only in GitHub Secrets and the Render environment variables (local dev: gitignored `.env`, see `.env.example`), never in images.
- Retrieved chunks are wrapped in delimiters and labeled as data in the prompt (prompt-injection defense).

## CI/CD plan

- `ci.yml` (PR): Ruff + mypy, unit tests with the LLM mocked, eval gate (QA + red-team against Groq; fails below threshold), Docker build without push.
- `deploy.yml` (main): test → build amd64 → push `ghcr.io/siddharth2704/ask-sid:<sha>` and `latest` → POST Render deploy hook with `imgURL=<image>:<sha>` → smoke test (`/health` version == sha, plus a canned `/chat`) → on success move the `last-good` tag to this SHA; on failure redeploy the `last-good` SHA.

## Success criteria / phase gates

≥90% on the 50-question eval, 0 leaks on the 30-prompt red-team set, p95 TTFT < 2 s. Phases 0–3 (skeleton → RAG → harness → guardrails) are the product; don't start a phase before the previous exit gate passes, and launch before touching Phase 4+ (vLLM lab, observability hardening, k3s/agents). Out of scope for v1: fine-tuning, user accounts, voice, multi-node Kubernetes.
