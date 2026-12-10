# Ask Sid: Phase 1 baseline eval, debugging and fixes

This document records what was done to take the Ask Sid chatbot from "RAG pipeline works on fake
data" to "real corpus ingested and passing a 50-question eval at 100%", what went wrong along the
way, why, and how each problem was fixed. It is written so every decision can be explained and
defended in an interview.

**Result in one line:** baseline 18/50 (36%) → 47/50 (94%) → 50/50 (100%), against a 90% gate,
with every fix aimed at a measured root cause rather than at the eval itself.

---

## 1. What Ask Sid is

A public chatbot that answers questions about Siddharth's work, projects and publications **only**
from Siddharth's own documents, cites the source document for every claim, and says "I don't know"
for anything outside them. Constraint: ₹0/month to run. It is also a learning vehicle for the
production LLM stack (serving, retrieval, evals, CI/CD, guardrails).

### Architecture (request path)

```
Browser (static chat UI, web/index.html)
   │  POST /chat  {message}
   ▼
FastAPI (async) ── Server-Sent Events stream back to the browser
   │
   ├─ Retrieval (app/rag/retrieve.py)
   │     query ─┬─ dense embedding  (Gemini gemini-embedding-001, 768 dims, hosted API)
   │            └─ sparse BM25      (Qdrant/bm25 via fastembed, runs locally on CPU)
   │     Qdrant Cloud: two prefetches (top 20 each), both filtered to tier = "public"
   │     → Reciprocal Rank Fusion → top k = 5 chunks
   │
   ├─ Prompt (app/prompts/answer_v2.txt + app/rag/answer.py)
   │     chunks wrapped in <context source="file.md" section="…"> … </context>
   │     and declared untrusted data (prompt-injection defense)
   │
   └─ Generation: Groq, model openai/gpt-oss-120b, temperature 0.2, streamed
         through an OpenAI-compatible client (provider = one env var)
   ▼
SSE events: "message" (tokens) … then "sources" (retrieved chunks) or "error"
```

### Key design decisions (and why)

| Decision | Why | Trade-off accepted |
|---|---|---|
| **RAG, not fine-tuning** | Facts change (new jobs, papers); RAG updates by re-ingesting, gives citations, and can refuse. Fine-tuning bakes facts into weights, can't cite, hallucinates confidently. | Answer quality depends on retrieval quality. |
| **Hybrid retrieval (BM25 + dense, fused with RRF)** | Dense embeddings capture meaning ("where did he study" ≈ "M.Sc. at DAU"); BM25 catches exact rare tokens that embeddings blur: names and acronyms like *BAANI*, *Vaachika*, *PESQ*, *GTX 1080*. RRF fuses by rank, so the two scores never need calibrating against each other. | Two retrieval calls per query; a local BM25 model in memory. |
| **Dense embeddings via hosted API (Gemini)** | Render free tier has 512 MB RAM; a local bge-small model got the container OOM-killed. | Network latency and a dependency on Gemini's free quota. |
| **Groq + gpt-oss-120b** | Free, very fast inference. `llama-3.3-70b-versatile` returned 404 on a free key (enterprise only). | Free-tier rate limits (see §4.3). |
| **One OpenAI-compatible interface for all providers** | Switching Groq → Gemini → local vLLM is a config change, not a code change. | Lowest-common-denominator API features. |
| **Privacy by upload policy, not by guardrails** | Anything indexed must be treated as public. The real boundary is what goes *into* the corpus. Every query is also filtered to `tier = public` in Qdrant. | Contact-only facts (phone, salary, notice period) are simply not indexed; the bot redirects to email. |
| **Corpus never in git** | `corpus/` is gitignored; the repo is public. | The corpus has to be kept and backed up separately. |
| **Render free tier, Docker, GitHub Actions, rollback tag** | ₹0, reproducible; every deploy is smoke-tested and the `last-good` tag only advances on success, so a bad config rolls back automatically. | Cold starts after ~15 min idle. |

---

## 2. The corpus

Six Markdown files, written as **self-contained factual sentences** (each paragraph restates the
subject: "Siddharth worked as …", not "He then …"). That matters because chunks are retrieved
individually; a chunk that says "he" with no antecedent is useless to the model.

| File | Content | Chunks |
|---|---|---|
| `about.md` | Summary, target roles, public profiles, what the chatbot is | 5 |
| `education.md` | M.Sc. Data Science (DAU), B.Sc. (Hons) CS (University of Delhi), achievements | 3 |
| `experience.md` | Belvilla (Business Analyst Intern), Hi-Tech Digital Solutions (Data Scientist Intern), Speech Research Lab (Research Intern) | 3 |
| `projects.md` | NeuroNote, ABSA sentiment forecasting, NVIDIA case study, The Sound of Time, Ask Sid | 5 |
| `publications.md` | BAANI (APSIPA ASC 2025), Vaachika (IALP 2025) | 3 |
| `skills.md` | LLMs, speech/NLP, ML frameworks, data/MLOps, analytics/BI | 5 |
| **Total** | | **24** |

**Chunking:** heading-aware, max 200 words with 30 words of overlap (words as a cheap proxy for
tokens, ~0.75 words per token). Each chunk keeps its source file and section heading, which become
the citation id and the label shown in the UI.

**Point ids:** `sha256("<file>:<chunk index>")`, so re-ingesting overwrites instead of
duplicating. Consequence learned in §4.6: a re-ingest never *removes* chunks.

### Content decisions made along the way

- **BAANI's MOS:** the resume said 4.58, the Drive manuscript said 4.18. The number was left out of
  the corpus until it was checked against the camera-ready paper: **4.18**. Rule followed: never
  index a number you can't source.
- **Belvilla:** only work that can be described publicly. A sentence explicitly says internal
  metrics, workbooks and homeowner data are confidential, so the bot refuses questions about them
  (and the eval tests that it does).
- **CoSSHI-V2 removed.** Siddharth had no official role in that project, so it was removed from
  `experience.md` and `publications.md`. A portfolio bot must not claim what you can't back up.
- **Name:** the corpus uses "Siddharth" / "Siddharth Kumar" throughout (originally "Sid"). The
  product keeps the name "Ask Sid".

---

## 3. The evaluation

`evals/qa.jsonl`: 50 hand-written cases; `evals/run_evals.py` streams each question through the
real `/chat` endpoint and scores the answer. It exits non-zero below `--min` (default 0.9), so it
can gate CI.

| Expect | Count | Pass condition |
|---|---|---|
| `answer` | 38 | does not refuse; contains every `must_include` group (any alternative in a group, case-insensitive); cites at least one expected source as `[file.md]` |
| `refuse` | 8 | contains "I don't know" (e.g. favourite movie, "has he worked at Google?", capital of France, Belvilla revenue, Belvilla homeowners, manager's opinion) |
| `contact` | 4 | contains "Contact Siddharth" (phone, salary, home address, notice period) |

The refusal cases are deliberately adversarial: questions that *sound* answerable (Kubernetes
certifications, class 12 marks) or that touch the confidential Belvilla data. A bot that is only
tested on questions it can answer will learn to never say "I don't know".

**Why keyword + citation scoring instead of LLM-as-judge?** It is deterministic, free, fast, and
every failure has an exact human-readable reason ("no citation of ['publications.md']"). The cost
is brittleness to formatting, which is exactly what surfaced in §4.1, and that was useful.

---

## 4. Timeline: problems, root causes, fixes

### 4.0 Environment setup (local Windows machine)

| Problem | Root cause | Fix |
|---|---|---|
| Cloud Claude session couldn't run ingest/eval | Keys live only in local `.env`; the container couldn't reach huggingface.co (BM25 model download) | Cloned the repo locally and ran everything there |
| `uv sync` failed on `onnxruntime` | Default Python was 3.15; onnxruntime 1.32 ships wheels only up to cp314 | `uv sync --python 3.13` |
| Ingest exited silently with **no output at all** | Process segfaulted (exit 139) while importing onnxruntime's native DLL; `-X faulthandler` showed `Windows fatal exception: access violation` in `onnxruntime/capi/_pybind_state.py` | Microsoft Visual C++ runtime was **14.32** (2022); newer onnxruntime builds need ≥ ~14.40. Updated the VC++ 2015–2022 Redistributable to **14.52**, then ingest worked |
| `.env` pointed at `QDRANT_COLLECTION=sample2` | The fake sample data collection | Switched to `public` so real and fake data never mix |

Debugging lesson: **a silent exit is a crash, not a success.** Run with `python -u -X faulthandler`
and print the exit code.

### 4.1 Baseline run: 18/50 (36%)

Reading the actual answers (not just the score) showed most "failures" were correct answers:

```
Sid trained neural vocoders for five Indian languages【experience.md】.
```

**Root cause 1: citation format.** gpt-oss models cite with full-width lenticular brackets
`【 】` (U+3010/U+3011), a habit from their training format, even though the prompt asks for
`[file.md]`. The eval (and the UI's source chips) look for `[file.md]`.

**Root cause 2: invisible Unicode.** q35 failed "missing Power BI" although the answer said
Power BI. `ascii()` revealed `Power BI`, a **narrow no-break space** (U+202F).

**Root cause 3: rate limits.** Several cases failed with
`stage: generate, type: RateLimitError, status: 429`. Groq's free tier limits tokens per minute;
each request carries ~5 chunks of context, and the default 1 s delay sent them too fast.

### 4.2 Fix: normalize model output on the server

In `app/rag/answer.py`, every streamed token goes through a character translation table:

```python
_NORMALIZE = str.maketrans({"【": "[", "】": "]", " ": " ", " ": " ", "‑": "-"})
```

Why this design:

- **Server-side, not in the eval:** the UI and any future client get clean citations too. Fixing
  only the scorer would hide a real user-facing bug.
- **Per character, not regex on whole strings:** streaming can split `【` and `projects.md` into
  separate tokens. A 1-to-1 character map is correct regardless of where token boundaries fall, with
  no buffering and no added latency.
- **Why not just prompt harder?** Prompting reduces but doesn't guarantee format; a deterministic
  post-process does. (Prompt and post-process together is belt and braces.)
- A unit test feeds the fix split across tokens: `["Hi‑Tech, Power BI ", "【",
  "projects.md", "】"]` → `"Hi-Tech, Power BI [projects.md]"`.

### 4.3 Fix: pace the eval to the provider's limits

Re-ran with `--delay 8`. Production traffic is one human at a time, so this is an eval-harness
concern. (Proper retries with backoff + jitter and a Gemini fallback are Phase 2 harness work.)

### 4.4 Second run: 47/50 (94%), already above the gate; the remaining 3 investigated anyway

| Case | What happened | Verdict | Fix |
|---|---|---|---|
| q06 "Where did he work as a Data Scientist Intern?" | Answer said `Hi‑Tech` with a **non-breaking hyphen** (U+2011) | Correct answer, formatting bug | Added U+2011 → `-` to the table |
| q12 "What did he use to serve LLMs in production?" | Answered vLLM, cited `[about.md]`; eval only accepted `experience.md` | Correct answer, too-strict test: `about.md` genuinely says the pipeline was "served with vLLM" | Added `about.md` as an accepted source. Defensible because the cited file really contains the fact. The test was wrong, not loosened to pass |
| q50 "What is his notice period?" | Replied "I don't know" instead of the contact redirect | **Real bug** | See §4.5 |

### 4.5 Fix: prompt v2, resolving a rule conflict

Prompt v1 had rule 4 ("if the context doesn't contain the answer, say I don't know") *before*
rule 5 ("if asked for phone/address/salary/notice period, say Contact …"). Notice period is never
in the context (by design: contact-only data isn't indexed), so both rules matched and the model
followed the first.

`answer_v2.txt` moves the contact rule above the refusal rule, widens it ("where Sid lives",
"salary expectations", "email"), and states the precedence explicitly: *"This rule takes precedence
over rule 5, even when the context does not mention the topic."* Prompts are versioned files
(`PROMPT_VERSION = "answer_v2"`); v1 is kept, so the change is reviewable and revertible.

**Third run: 50/50 (100%).**

### 4.6 Renaming "Sid" → "Siddharth" and removing CoSSHI-V2

- Renamed throughout the corpus, prompt, fixed replies ("I don't know based on Siddharth's
  documents.", "Contact Siddharth at …"), UI text, eval questions and tests. The UI's example
  questions and the deploy smoke test still said "Alex" (left over from the fake sample corpus);
  they now say Siddharth. The fake `corpus_sample/` keeps "Alex Sample" on purpose, so no made-up
  facts carry a real name.
- Eval q20 (about CoSSHI-V2) was replaced with "Which GPU was BAANI trained on?" (GTX 1080), so the
  set stays at 50.
- **Stale-chunk trap:** point ids are `file:index`, so removing a paragraph shortens a file's chunk
  list and the old last chunk (containing CoSSHI) would survive a re-ingest. Fix: delete the `public`
  collection and re-ingest from scratch (25 → 24 chunks), then verify by scrolling every point that
  no chunk contains "CoSSHI" or a bare "Sid".
- **Fourth run: 50/50 (100%).**

### 4.7 UI: Markdown showed as raw `**`

The UI deliberately renders model output with `textContent`, never `innerHTML`: model output is
untrusted (a poisoned document could make it emit `<img onerror=…>`). So `**bold**` showed
literally. Added a small renderer in `web/index.html` that supports **bold**, *italic*, `code`,
`# headings` and `- bullets` by **building DOM nodes** (`createElement` + text nodes). It stays
XSS-safe with no sanitizer library, and an unclosed `**` mid-stream just shows as text until
its pair arrives.

---

### 4.8 Greetings and "what can you do?"

Saying "Hi" used to go through retrieval and the LLM, which found nothing relevant and replied
"I don't know based on Siddharth's documents." That is correct by the rules, but a bad first
impression.

`app/rag/smalltalk.py` short-circuits small talk **before** retrieval: if the *whole* message
(lower-cased, trailing punctuation stripped) is a greeting ("hi", "hello!", "good morning",
"hey there"), a capability question ("what can you do?", "help", "who are you") or thanks, the
server streams a fixed reply listing what the bot covers (experience, publications, projects,
skills, education) using the same SSE event shape (`message`, empty `sources`, `done`).

Why this design:

- **Deterministic and free:** no Qdrant query, no Groq tokens, instant, always worded the same.
  An LLM-generated greeting could drift, or invent capabilities the bot doesn't have.
- **Whole-message match only:** "hi, where did Siddharth study?" still goes to RAG, and
  "history of BAANI" (starts with "hi") is not mistaken for a greeting. Both are unit-tested.
- **Same SSE contract:** the UI needed no changes, and the reply's Markdown bullets render via
  the renderer from §4.7.
- **Trade-off:** the capability list is hand-written, so it must be updated when the corpus gains
  a new area (a test checks that it names every current area).

---

## 5. Results summary

| Run | Change | Score |
|---|---|---|
| 1 | Baseline (real corpus, prompt v1, 1 s delay) | 18/50 (36%) |
| 2 | Normalize `【】` / U+202F; 8 s delay | 47/50 (94%) |
| 3 | Prompt v2 (contact precedence), U+2011, q12 source | **50/50 (100%)** |
| 4 | Sid → Siddharth, CoSSHI-V2 removed, collection rebuilt | **50/50 (100%)** |

By category on run 4: about 5/5, contact 4/4, education 3/3, experience 14/14, projects 4/4,
publications 12/12, refuse 8/8. Unit tests: 45 passing (after §4.8); ruff and mypy (strict) clean.

---

## 6. Honest limitations (say these before the interviewer does)

1. **Small, self-written eval.** 50 cases written by the system's author can share the author's
   blind spots. Mitigation: refusal and contact cases are included on purpose; next step is a
   30-prompt red-team set (prompt injection, data exfiltration, jailbreaks) and questions from
   other people.
2. **Single runs at temperature 0.2.** LLM output is non-deterministic; a 100% score is one sample.
   Run the eval several times and report the mean/min before treating it as stable.
3. **Keyword scoring is brittle in both directions.** It can fail correct answers (as §4.1 showed)
   and could pass an answer that contains the keyword in a wrong sentence. An LLM-as-judge or
   human spot-check would complement it.
4. **`sources` SSE event lists every retrieved chunk,** even on refusals. The UI already shows only
   sources the answer actually cites, but the API should do the same.
5. **No relevance threshold.** Retrieval always returns top-5; out-of-scope questions rely on the
   model refusing. A score cut-off would let the server refuse before calling the LLM (cheaper,
   safer).
6. **Rate limits handled only by pacing.** Retries with exponential backoff + jitter and a Gemini
   fallback are planned for Phase 2.
7. **TTFT not yet measured** against the p95 < 2 s target; Render free-tier cold starts will
   dominate it.
8. **Normalization table is a list of known offenders,** not a general solution. Unicode NFKC
   normalization was considered and checked: it fixes the two no-break spaces, but leaves `【 】`
   unchanged (they have no compatibility mapping), turns U+2011 into U+2010 rather than an ASCII
   `-`, and would also rewrite legitimate text (ligatures, superscripts, full-width forms). An
   explicit table is more predictable.

---

## 7. Likely interview questions and answers

**Why RAG instead of fine-tuning on your resume?**
Facts change and must be citable and refusable. RAG updates by re-ingesting a file, every answer
points to its source, and "not in the context" is a detectable state. Fine-tuning a model on a few
pages would memorize style, not reliably facts, and it would hallucinate fluently.

**Why hybrid search? Wouldn't embeddings alone do?**
Embeddings are weak on rare exact tokens: paper names (BAANI, Vaachika), metrics (PESQ, MCD),
hardware (GTX 1080). BM25 nails those but misses paraphrase. RRF combines them by rank, so I don't
have to normalize two incomparable score scales.

**What's RRF?**
Each document's fused score is Σ 1/(k + rank) over the ranked lists it appears in. It rewards
documents that rank well in either list and needs no score calibration.

**How do you stop the model making things up?**
Answer only from `<context>`, cite each claim, an exact refusal string when the context lacks the
answer, low temperature, and an eval with 8 refusal cases that fails the build if the model starts
guessing. Plus the corpus is written as unambiguous, self-contained sentences.

**How do you defend against prompt injection?**
Retrieved text is wrapped in `<context>` tags and the system prompt declares it untrusted data. More
importantly, the corpus is only my own reviewed documents (the upload policy is the real security
boundary), retrieval is filtered to the public tier, and the UI never renders model output as HTML.

**How do you keep private data private?**
Three tiers. Public data is indexed. Contact-only data (phone, address, salary, notice period) is
*not indexed at all*, and the bot redirects to email. Never-tier data (IDs, finances, employer-
confidential data) never enters any part of the pipeline. You can't leak what was never indexed.

**Your eval went from 36% to 100%. Did you just tune to the test?**
No. I read the failing answers first. The jump from 36% came from fixing a real output-format bug
(full-width brackets broke citations for users too) and pacing around rate limits, not from changing
expectations. Only one test case was changed (q12), because the model cited a file that genuinely
contains the fact. The one real model bug (notice period) was a genuine rule conflict in the prompt.
And the limitations in §6 are where it could still be overfit.

**Why did the score jump so much from one fix?**
Because the scorer requires a citation in `[file.md]` form for 38 of 50 cases. One systematic format
difference failed most answerable cases at once. Lesson: always look at raw outputs, not just the
aggregate; the aggregate said "the model is bad", the outputs said "the model is right, the format
is different".

**Why fix citations on the server rather than in the scorer?**
The UI parses the same `[file.md]` format to show source chips, so users were affected too. Fixing
the scorer would have hidden a product bug.

**Why translate per character instead of a regex?**
Tokens stream separately; `【` can arrive alone. A 1:1 character map is boundary-independent,
stateless and adds no latency. A regex would need to buffer across tokens.

**What did the Windows crash teach you?**
A silent exit with no output is a crash. `-X faulthandler` pinpointed a native access violation
inside onnxruntime's DLL import, the runtime DLL versions showed a 2022 VC++ runtime, and updating
it fixed the problem. Production (Linux container) was never affected; it was a local-environment
issue.

**Why did you have to delete the collection to remove CoSSHI-V2?**
Point ids are deterministic (`file:chunk_index`), which makes re-ingest idempotent but means it only
upserts. If a file gets shorter, its trailing chunk ids are never overwritten. A full rebuild (or
deleting by `source` before upserting) is required; I verified by scanning all points afterwards.

**What would you do next?**
Relevance threshold and cite-only-used sources (finish Phase 1); red-team eval; retries/backoff and
Gemini fallback, token budgets and a semantic cache (Phase 2); then guardrails (Phase 3); measure
p95 TTFT; run the eval in CI on every PR.

---

## 8. How to reproduce

```bash
# one-time
uv sync --python 3.13                     # onnxruntime has no cp315 wheels yet
cp .env.example .env                      # fill in keys; QDRANT_COLLECTION=public

# ingest (corpus/ is gitignored and kept outside git)
uv run --env-file .env python -m app.rag.ingest corpus

# run the app and the eval
uv run --env-file .env uvicorn app.main:app --port 8000
uv run python -m evals.run_evals --url http://localhost:8000 --delay 8

# checks
uv run pytest -q && uv run ruff check . && uv run ruff format --check . && uv run mypy
```

Windows note: if ingest exits with no output, run it with `python -u -X faulthandler` and check
the Visual C++ 2015–2022 runtime version (needs ≥ ~14.40 for current onnxruntime).
