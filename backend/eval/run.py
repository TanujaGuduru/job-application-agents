"""Evaluation harness for the application agents.

    python -m eval.run                                              # configured LLM
    LLM_PROVIDER=fake EMBEDDINGS_PROVIDER=hash python -m eval.run   # offline smoke run

Metrics (averaged over the job descriptions in dataset.jsonl)
- requirement_recall    expected requirements found by the analyst agent
- gap_recall            expected gaps correctly flagged (skills the profile lacks)
- coverage_recall       requirements the profile does satisfy that were marked covered
- bullet_grounding      bullets citing at least one real evidence item
- number_faithfulness   bullets whose numbers all appear in the cited evidence (no invented metrics)
- critic_approval       final drafts approved by the critic; avg_revisions = writer<->critic loops
- ranking_ok            jobs that fit the profile score higher than the one that doesn't
"""

from __future__ import annotations

import json
import statistics
from datetime import UTC, datetime
from pathlib import Path

from app.agents.graph import unsupported_numbers
from app.config import BACKEND_DIR, get_settings
from app.llm import get_llm
from app.main import get_agents
from app.rag.profile_store import ingest_profile

EVAL_DIR = Path(__file__).parent


def found(term: str, texts: list[str]) -> bool:
    return any(term.lower() in t.lower() for t in texts)


def recall(expected: list[str], texts: list[str]) -> float | None:
    return sum(found(e, texts) for e in expected) / len(expected) if expected else None


def mean(values: list) -> float:
    vals = [v for v in values if v is not None]
    return round(statistics.mean(vals), 3) if vals else 0.0


def run() -> dict:
    ingest_profile(reset=True)
    rows = [json.loads(x) for x in (EVAL_DIR / "dataset.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    results = []
    for row in rows:
        jd = (BACKEND_DIR / "data" / "jobs" / f"{row['job']}.md").read_text(encoding="utf-8")
        r = get_agents().run(jd)
        a = r["analysis"]
        reqs = a["must_have"] + a["nice_to_have"]
        covered = [m["requirement"] for m in r["matches"] if m["covered"]]
        bullets = r["draft"]["bullets"]
        grounded = [bool(b["evidence"]) for b in bullets]
        faithful = [
            bool(b["evidence"])
            and not unsupported_numbers(b["text"], [f"{e['section']} {e['text']}" for e in b["evidence"]])
            for b in bullets
        ]
        rec = {
            "job": row["job"],
            "match_score": r["match_score"],
            "requirement_recall": recall(row["expected_requirements"], reqs),
            "gap_recall": recall(row["expected_gaps"], r["gaps"]),
            "coverage_recall": recall(row["expected_covered"], covered),
            "bullet_grounding": mean(grounded) if bullets else None,
            "number_faithfulness": mean(faithful) if bullets else None,
            "approved": r["approved"],
            "revisions": r["revisions"],
            "latency_ms": r["latency_ms"],
        }
        results.append(rec)
        print(json.dumps(rec))

    by_job = {x["job"]: x["match_score"] for x in results}
    ranking_ok = None
    if {"genai_engineer", "forward_deployed_engineer", "ml_platform_engineer"} <= by_job.keys():
        ranking_ok = min(by_job["genai_engineer"], by_job["forward_deployed_engineer"]) > by_job["ml_platform_engineer"]
    summary = {
        "llm": get_llm().name,
        "embeddings": get_settings().embeddings_provider,
        "timestamp": datetime.now(UTC).isoformat(timespec="seconds"),
        "jobs": len(results),
        **{
            k: mean([x[k] for x in results])
            for k in ("requirement_recall", "gap_recall", "coverage_recall", "bullet_grounding", "number_faithfulness")
        },
        "critic_approval": mean([float(x["approved"]) for x in results]),
        "avg_revisions": mean([x["revisions"] for x in results]),
        "ranking_ok": ranking_ok,
        "avg_latency_ms": int(mean([x["latency_ms"] for x in results])),
    }
    return {"summary": summary, "results": results}


def write_report(report: dict) -> Path:
    out = EVAL_DIR / "results"
    out.mkdir(exist_ok=True)
    s = report["summary"]
    slug = s["llm"].replace(":", "_").replace("/", "_")
    (out / f"{slug}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    lines = [f"# Eval report: `{s['llm']}`", "", f"_{s['timestamp']}_", "", "| Metric | Value |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in s.items() if k not in ("llm", "timestamp")]
    lines += ["", "| job | match score | approved | revisions |", "|---|---|---|---|"]
    lines += [
        f"| {r['job']} | {r['match_score']:.0%} | {r['approved']} | {r['revisions']} |" for r in report["results"]
    ]
    path = out / f"{slug}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


if __name__ == "__main__":
    rep = run()
    print(json.dumps(rep["summary"], indent=2))
    print(f"Report written to {write_report(rep)}")
