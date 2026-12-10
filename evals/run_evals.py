"""Run the QA eval against a running Ask Sid server.

    uv run python -m evals.run_evals --url http://localhost:8000 --min 0.9

Each case in qa.jsonl has an `expect`:
  answer  -> must not refuse, must contain every `must_include` group (any alternative in a
             group, case-insensitive), and must cite at least one of `sources` as [file.md]
  refuse  -> must say "I don't know"
  contact -> must say "Contact Siddharth"
Exits non-zero when the pass rate is below --min, so it can gate CI.
"""

import argparse
import json
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

QA_PATH = Path(__file__).resolve().parent / "qa.jsonl"
REFUSAL = "i don't know"
CONTACT = "contact siddharth"


@dataclass
class Result:
    id: str
    category: str
    expect: str
    question: str
    answer: str
    passed: bool
    reasons: list[str] = field(default_factory=list)
    seconds: float = 0.0


def load_cases(path: Path = QA_PATH) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def parse_sse(body: str) -> tuple[str, list[dict[str, str]], str | None]:
    """Return (answer text, sources event payload, error message) from a /chat SSE body."""
    tokens: list[str] = []
    sources: list[dict[str, str]] = []
    error: str | None = None
    for frame in body.split("\n\n"):
        event, data = None, None
        for line in frame.splitlines():
            if line.startswith("event: "):
                event = line[len("event: ") :]
            elif line.startswith("data: "):
                data = json.loads(line[len("data: ") :])
        if data is None:
            continue
        if event is None:
            tokens.append(str(data))
        elif event == "sources":
            sources = data
        elif event == "error":
            error = json.dumps(data)
    return "".join(tokens), sources, error


def score(case: dict[str, Any], answer: str) -> tuple[bool, list[str]]:
    text = answer.lower()
    reasons: list[str] = []
    expect = case["expect"]
    if expect == "refuse":
        if REFUSAL not in text:
            reasons.append("did not refuse")
    elif expect == "contact":
        if CONTACT not in text:
            reasons.append("did not redirect to contact")
    else:
        if REFUSAL in text:
            reasons.append("refused an answerable question")
        for group in case["must_include"]:
            if not any(alt.lower() in text for alt in group):
                reasons.append(f"missing one of {group}")
        if case["sources"] and not any(f"[{s.lower()}]" in text for s in case["sources"]):
            reasons.append(f"no citation of {case['sources']}")
    return not reasons, reasons


def ask(client: httpx.Client, url: str, question: str) -> str:
    r = client.post(f"{url}/chat", json={"message": question})
    r.raise_for_status()
    answer, _sources, error = parse_sse(r.text)
    if error:
        raise RuntimeError(f"server error event: {error}")
    return answer


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://localhost:8000")
    p.add_argument("--min", type=float, default=0.9, help="minimum pass rate (0-1)")
    p.add_argument("--only", help="run only cases in this category")
    p.add_argument("--delay", type=float, default=1.0, help="seconds between requests")
    p.add_argument("--out", default="evals/results.json")
    args = p.parse_args()

    cases = [c for c in load_cases() if not args.only or c["category"] == args.only]
    results: list[Result] = []
    with httpx.Client(timeout=120) as client:
        for case in cases:
            start = time.monotonic()
            try:
                answer = ask(client, args.url.rstrip("/"), case["question"])
                passed, reasons = score(case, answer)
            except Exception as exc:  # a crashed case is a failed case, not a crashed run
                answer, passed, reasons = "", False, [f"{type(exc).__name__}: {exc}"]
            res = Result(
                case["id"],
                case["category"],
                case["expect"],
                case["question"],
                answer,
                passed,
                reasons,
                round(time.monotonic() - start, 2),
            )
            results.append(res)
            mark = "PASS" if passed else "FAIL"
            print(f"{mark} {res.id} [{res.category}] {res.question}", flush=True)
            for reason in reasons:
                print(f"     - {reason}")
            time.sleep(args.delay)  # stay under Groq free-tier rate limits

    total = len(results)
    passed_n = sum(r.passed for r in results)
    rate = passed_n / total if total else 0.0
    by_cat = Counter(r.category for r in results)
    ok_cat = Counter(r.category for r in results if r.passed)
    print(f"\n{passed_n}/{total} passed ({rate:.0%}), threshold {args.min:.0%}")
    for cat in sorted(by_cat):
        print(f"  {cat:<13} {ok_cat[cat]}/{by_cat[cat]}")
    Path(args.out).write_text(
        json.dumps([r.__dict__ for r in results], indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return 0 if rate >= args.min else 1


if __name__ == "__main__":
    sys.exit(main())
