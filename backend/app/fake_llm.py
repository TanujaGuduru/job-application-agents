"""Deterministic offline stand-in for an LLM (LLM_PROVIDER=fake) used by tests, CI and demos without keys."""

from __future__ import annotations

import json
import re

_WORD = re.compile(r"[a-z0-9+#]+")
_STOP = set(
    "the a an is are to of and or in on for with as such like at by our we you your experience years year"
    " strong hands working work using use similar plus".split()
)
_EVID = re.compile(r"^- \[(\w+)\] \(([^)]*)\) (.*)$", re.MULTILINE)


def keywords(text: str) -> set[str]:
    out = set()
    for w in _WORD.findall(text.lower()):
        if w in _STOP or len(w) < 2:
            continue
        if len(w) > 4 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.add(w)
    return out


def overlap(a: str, b: str) -> float:
    ka = keywords(a)
    return len(ka & keywords(b)) / len(ka) if ka else 0.0


def _field(prompt: str, name: str) -> str:
    m = re.search(rf"^{name}:\s*(.*)$", prompt, re.MULTILINE)
    return m.group(1).strip() if m else ""


class FakeLLM:
    name = "fake:heuristic"

    def complete(self, system: str, prompt: str, *, task: str = "generic") -> str:
        handler = getattr(self, f"_{task}", None)
        return handler(prompt) if handler else "{}"

    def _analyze(self, prompt: str) -> str:
        jd = prompt.split("JOB DESCRIPTION:", 1)[-1].strip()
        lines = [line.strip() for line in jd.splitlines() if line.strip()]
        first = lines[0] if lines else ""
        role, _, rest = first.partition(",")
        company = rest.split("(")[0].strip()
        buckets: dict[str, list[str]] = {"must": [], "nice": [], "resp": []}
        bucket = None
        for line in lines[1:]:
            low = line.lower()
            if not line.startswith("-"):
                if any(k in low for k in ("requirement", "looking for", "qualification", "must")):
                    bucket = "must"
                elif any(k in low for k in ("nice", "bonus", "plus", "preferred")):
                    bucket = "nice"
                elif any(k in low for k in ("responsibilit", "what you", "you will", "you'll")):
                    bucket = "resp"
                continue
            if bucket:
                buckets[bucket].append(line.lstrip("- ").strip())
        keys = sorted({w for r in buckets["must"] + buckets["nice"] for w in keywords(r)})[:15]
        return json.dumps(
            {
                "role_title": role.strip(),
                "company": company,
                "seniority": "",
                "must_have": buckets["must"],
                "nice_to_have": buckets["nice"],
                "responsibilities": buckets["resp"],
                "keywords": keys,
            }
        )

    def _match(self, prompt: str) -> str:
        req = _field(prompt, "REQUIREMENT")
        ids = [eid for eid, sec, text in _EVID.findall(prompt) if overlap(req, f"{sec} {text}") >= 0.5]
        return json.dumps({"covered": bool(ids), "evidence_ids": ids, "reason": "keyword overlap (fake)"})

    def _write(self, prompt: str) -> str:
        role = _field(prompt, "ROLE")
        reqs = _field(prompt, "KEY REQUIREMENTS")
        evidence = _EVID.findall(prompt.split("EVIDENCE:", 1)[-1])
        ranked = sorted(evidence, key=lambda e: overlap(reqs, e[2]), reverse=True)[:6]
        bullets = [{"text": text, "evidence_ids": [eid]} for eid, _, text in ranked]
        highlights = "; ".join(t[:70] for _, _, t in ranked[:2]) or "my recent engineering work"
        cover = (
            f"Dear Hiring Team, I am excited to apply for the {role} position. "
            f"My recent work maps closely to what you are looking for, in particular: {highlights}. "
            "I enjoy owning problems end to end, from understanding what users need to shipping reliable, "
            "well-tested systems and measuring whether they actually work. I have built and deployed LLM "
            "applications in production, written evaluation sets to track quality, and worked closely with "
            "customers to turn feedback into improvements. I would welcome the chance to bring the same focus "
            "on practical, measurable results to your team, and to keep learning the parts of your stack that "
            "are new to me. Thank you for your time and consideration; I look forward to speaking with you."
        )
        return json.dumps({"summary": f"Engineer applying for {role}.", "bullets": bullets, "cover_note": cover})

    def _critique(self, prompt: str) -> str:
        return json.dumps({"approved": True, "issues": [], "instructions": ""})
