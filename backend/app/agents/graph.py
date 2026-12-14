"""Multi-agent application writer (LangGraph).

                      ┌─► matcher(req 1) ─┐
    analyst ──Send()──┼─► matcher(req 2) ─┼─► aggregate ─► writer ─► critic ─► finalize
                      └─► matcher(req n) ─┘                 ▲           │
                                                            └─ revise ◄─┘ (not approved,
                                                                           revisions left)
- analyst:   JD → structured requirements
- matcher:   one parallel RAG agent per requirement (map), retrieves candidate evidence and
             judges whether it really demonstrates the requirement
- aggregate: reduce → weighted match score + gaps
- writer:    tailored bullets (each citing evidence ids) + cover note
- critic:    deterministic fact checks (citations exist, numbers appear in evidence)
             + LLM review; sends specific feedback back to the writer
"""

from __future__ import annotations

import json
import operator
import re
import time
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from app.agents import prompts as P
from app.llm import LLM, complete_json
from app.rag.profile_store import ProfileStore

MUST_WEIGHT, NICE_WEIGHT = 1.0, 0.3
_NUM = re.compile(r"\d+(?:[.,]\d+)*")


class AppState(TypedDict, total=False):
    job_description: str
    analysis: dict
    matches: Annotated[list[dict], operator.add]
    match_score: float
    gaps: list[str]
    draft: dict
    critiques: Annotated[list[dict], operator.add]
    approved: bool
    revisions: int


class MatchTask(TypedDict):
    requirement: str
    kind: str  # must | nice


def _as_list(value) -> list[str]:
    if isinstance(value, str):
        value = [value]
    return [str(v).strip() for v in value or [] if str(v).strip()]


def numbers_in(text: str) -> set[str]:
    return {n.replace(",", "") for n in _NUM.findall(text)}


def unsupported_numbers(bullet: str, evidence_texts: list[str]) -> set[str]:
    available = set().union(*(numbers_in(t) for t in evidence_texts)) if evidence_texts else set()
    return numbers_in(bullet) - available


def format_evidence(items: list[dict]) -> str:
    return "\n".join(f"- [{e['id']}] ({e['section']}) {e['text']}" for e in items)


class ApplicationAgents:
    def __init__(self, llm: LLM, store: ProfileStore, *, k: int = 3, max_revisions: int = 2):
        self.llm = llm
        self.store = store
        self.k = k
        self.max_revisions = max_revisions
        self.graph = self._build()

    # ---------------- agents ----------------
    def analyst(self, s: AppState) -> AppState:
        out = complete_json(
            self.llm,
            P.ANALYST_SYSTEM,
            P.ANALYST_PROMPT.format(jd=s["job_description"]),
            task="analyze",
            default={"role_title": "", "company": "", "must_have": [], "nice_to_have": []},
        )
        analysis = {
            "role_title": str(out.get("role_title") or "the role"),
            "company": str(out.get("company") or "the company"),
            "seniority": str(out.get("seniority") or ""),
            "must_have": _as_list(out.get("must_have"))[:10],
            "nice_to_have": _as_list(out.get("nice_to_have"))[:6],
            "responsibilities": _as_list(out.get("responsibilities"))[:8],
            "keywords": _as_list(out.get("keywords"))[:15],
        }
        return {"analysis": analysis, "revisions": 0}

    @staticmethod
    def fan_out(s: AppState) -> list[Send]:
        a = s["analysis"]
        tasks = [Send("matcher", {"requirement": r, "kind": "must"}) for r in a["must_have"]]
        tasks += [Send("matcher", {"requirement": r, "kind": "nice"}) for r in a["nice_to_have"]]
        return tasks or [Send("aggregate", s)]

    def matcher(self, task: MatchTask) -> AppState:
        hits = [h.to_dict() for h in self.store.search(task["requirement"], self.k)]
        if not hits:
            verdict = {"covered": False, "evidence_ids": [], "reason": "no profile data"}
        else:
            verdict = complete_json(
                self.llm,
                P.MATCHER_SYSTEM,
                P.MATCHER_PROMPT.format(requirement=task["requirement"], evidence=format_evidence(hits)),
                task="match",
                default={"covered": False, "evidence_ids": []},
            )
        valid_ids = {h["id"] for h in hits}
        ids = [i for i in _as_list(verdict.get("evidence_ids")) if i in valid_ids]
        covered = bool(verdict.get("covered")) and bool(ids)
        return {
            "matches": [
                {
                    "requirement": task["requirement"],
                    "kind": task["kind"],
                    "covered": covered,
                    "reason": str(verdict.get("reason", "")),
                    "evidence": [h for h in hits if h["id"] in ids] if covered else [],
                    "candidates": hits,
                }
            ]
        }

    def aggregate(self, s: AppState) -> AppState:
        matches = s.get("matches", [])
        total = sum(MUST_WEIGHT if m["kind"] == "must" else NICE_WEIGHT for m in matches)
        got = sum((MUST_WEIGHT if m["kind"] == "must" else NICE_WEIGHT) for m in matches if m["covered"])
        gaps = [m["requirement"] for m in matches if not m["covered"]]
        return {"match_score": round(got / total, 3) if total else 0.0, "gaps": gaps}

    def _evidence_pool(self, s: AppState) -> list[dict]:
        pool: dict[str, dict] = {}
        for m in s.get("matches", []):
            for e in m["evidence"]:
                pool.setdefault(e["id"], e)
        return list(pool.values())

    def writer(self, s: AppState) -> AppState:
        a = s["analysis"]
        feedback = ""
        if s.get("critiques"):
            last = s["critiques"][-1]
            feedback = "\nREVIEWER FEEDBACK ON YOUR PREVIOUS DRAFT (fix all of it):\n" + "\n".join(
                f"- {i}" for i in last["issues"]
            )
            if last.get("instructions"):
                feedback += f"\n{last['instructions']}"
        out = complete_json(
            self.llm,
            P.WRITER_SYSTEM,
            P.WRITER_PROMPT.format(
                role=a["role_title"],
                company=a["company"],
                requirements="; ".join(a["must_have"] + a["nice_to_have"]),
                keywords=", ".join(a["keywords"]),
                gaps=", ".join(s.get("gaps", [])) or "none",
                evidence=format_evidence(self._evidence_pool(s)) or "(no matching evidence)",
                feedback=feedback,
            ),
            task="write",
            default={"summary": "", "bullets": [], "cover_note": ""},
        )
        bullets = []
        for b in out.get("bullets") or []:
            if isinstance(b, dict) and str(b.get("text", "")).strip():
                bullets.append({"text": str(b["text"]).strip(), "evidence_ids": _as_list(b.get("evidence_ids"))})
        draft = {
            "summary": str(out.get("summary", "")),
            "bullets": bullets,
            "cover_note": str(out.get("cover_note", "")),
        }
        return {"draft": draft}

    def critic(self, s: AppState) -> AppState:
        a, draft = s["analysis"], s["draft"]
        pool = {e["id"]: e for e in self._evidence_pool(s)}
        issues: list[str] = []
        # deterministic fact checks
        if not draft["bullets"]:
            issues.append("The draft has no bullets.")
        for b in draft["bullets"]:
            cited = [pool[i] for i in b["evidence_ids"] if i in pool]
            if not cited:
                issues.append(f'Bullet "{b["text"][:60]}" cites no valid evidence id.')
                continue
            bad = unsupported_numbers(b["text"], [f"{e['section']} {e['text']}" for e in cited])
            if bad:
                issues.append(f'Bullet "{b["text"][:60]}" uses numbers not in its evidence: {", ".join(sorted(bad))}.')
        words = len(draft["cover_note"].split())
        if not 80 <= words <= 220:
            issues.append(f"Cover note is {words} words; keep it between 120 and 180.")
        hard_fail = bool(issues)
        # LLM review
        cited_ids = {i for b in draft["bullets"] for i in b["evidence_ids"]}
        review = complete_json(
            self.llm,
            P.CRITIC_SYSTEM,
            P.CRITIC_PROMPT.format(
                role=a["role_title"],
                company=a["company"],
                requirements="; ".join(a["must_have"]),
                draft=json.dumps(draft, indent=1),
                evidence=format_evidence([pool[i] for i in cited_ids if i in pool]),
            ),
            task="critique",
            default={"approved": True, "issues": [], "instructions": ""},
        )
        issues += _as_list(review.get("issues"))
        approved = not hard_fail and bool(review.get("approved"))
        critique = {
            "round": s.get("revisions", 0) + 1,
            "approved": approved,
            "issues": issues,
            "instructions": str(review.get("instructions", "")),
        }
        return {"critiques": [critique], "approved": approved}

    def revise(self, s: AppState) -> AppState:
        return {"revisions": s.get("revisions", 0) + 1}

    def route_after_critic(self, s: AppState) -> str:
        if s["approved"] or s.get("revisions", 0) >= self.max_revisions:
            return END
        return "revise"

    def _build(self):
        g = StateGraph(AppState)
        g.add_node("analyst", self.analyst)
        g.add_node("matcher", self.matcher)
        g.add_node("aggregate", self.aggregate)
        g.add_node("writer", self.writer)
        g.add_node("critic", self.critic)
        g.add_node("revise", self.revise)
        g.add_edge(START, "analyst")
        g.add_conditional_edges("analyst", self.fan_out, ["matcher", "aggregate"])
        g.add_edge("matcher", "aggregate")
        g.add_edge("aggregate", "writer")
        g.add_edge("writer", "critic")
        g.add_conditional_edges("critic", self.route_after_critic, ["revise", END])
        g.add_edge("revise", "writer")
        return g.compile()

    # ---------------- public ----------------
    def run(self, job_description: str) -> dict:
        start = time.perf_counter()
        trace: list[str] = []
        final: AppState = {}
        for update in self.graph.stream({"job_description": job_description}, stream_mode="updates"):
            for node, delta in update.items():
                trace.append(node)
                for key, value in (delta or {}).items():
                    if key in ("matches", "critiques"):
                        final[key] = final.get(key, []) + value
                    else:
                        final[key] = value
        draft = final.get("draft", {"summary": "", "bullets": [], "cover_note": ""})
        pool = {e["id"]: e for e in self._evidence_pool(final)}
        for b in draft["bullets"]:
            b["evidence"] = [pool[i] for i in b["evidence_ids"] if i in pool]
        matches = sorted(final.get("matches", []), key=lambda m: (m["kind"] != "must", not m["covered"]))
        return {
            "analysis": final.get("analysis", {}),
            "match_score": final.get("match_score", 0.0),
            "matches": [{k: v for k, v in m.items() if k != "candidates"} for m in matches],
            "gaps": final.get("gaps", []),
            "draft": draft,
            "critiques": final.get("critiques", []),
            "approved": final.get("approved", False),
            "revisions": final.get("revisions", 0),
            "trace": trace,
            "latency_ms": int((time.perf_counter() - start) * 1000),
        }

    def mermaid(self) -> str:
        return self.graph.get_graph().draw_mermaid()
