# Job Application Agents (multi-agent LangGraph + RAG)

Paste a job description and a team of AI agents reads it, **retrieves your matching experience from your own
resume with RAG**, and drafts **tailored resume bullets and a cover note**, then a critic agent fact-checks the draft and
sends it back for revision. Every bullet links to the line of your profile it came from, and **numbers can't be invented**:
any metric in a bullet must appear in the cited evidence.

![CI](https://github.com/TanujaGuduru/job-application-agents/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.12-blue) ![LangGraph](https://img.shields.io/badge/LangGraph-1.3-purple)
![FastAPI](https://img.shields.io/badge/FastAPI-0.168-teal) ![React](https://img.shields.io/badge/React-19-61dafb)

> **Demo video:** _add link_ · **Live demo:** _add link_

**Stack:** LangGraph (map-reduce with `Send`, reflection loop) · LangChain (Groq / OpenAI / Anthropic / Ollama) ·
ChromaDB + FastEmbed · FastAPI · React + TypeScript · SQLite · Docker · GitHub Actions

---

## The agents

```mermaid
flowchart LR
    JD[/Job description/] --> AN[Analyst agent<br/><i>extract must-have and<br/>nice-to-have requirements</i>]
    AN -->|"Send() × N<br/>(parallel)"| M1[Matcher agent<br/>req 1]
    AN --> M2[Matcher agent<br/>req 2]
    AN --> MN[Matcher agent<br/>req n]
    P[(Your profile<br/>vector store)] -.RAG.-> M1 & M2 & MN
    M1 & M2 & MN --> AG[Aggregate<br/><i>weighted match score + gaps</i>]
    AG --> W[Writer agent<br/><i>bullets citing evidence ids<br/>+ cover note</i>]
    W --> C{Critic agent<br/><i>fact checks + review</i>}
    C -->|approved| OUT[/Tailored application/]
    C -->|issues, revisions left| W
```

| Agent | Job | Output |
|---|---|---|
| **Analyst** | Turns a messy JD into atomic requirements | role, company, must-have, nice-to-have, keywords |
| **Matcher** ×N (parallel) | One per requirement: retrieves your top evidence (RAG) and judges whether it *directly* demonstrates the requirement | covered / not covered, evidence ids, reason |
| **Aggregate** | Reduce step | match score (must-have ×1.0, nice-to-have ×0.3) and a gap list |
| **Writer** | Drafts 5–7 ATS-friendly bullets plus a 120–180 word cover note, citing evidence ids; never claims gaps | draft |
| **Critic** | Deterministic checks (every bullet cites real evidence; every number appears in that evidence; cover-note length) plus an LLM hiring-manager review | approve, or specific revision instructions |

## Design decisions

| Decision | Why |
|---|---|
| **Map-reduce with LangGraph `Send`** | Requirements are independent, so one matcher per requirement runs in parallel. Latency stays flat as JDs get longer, and each matcher has a small, focused prompt, which gives more reliable judgements than one giant "match everything" prompt. |
| **Evidence = one resume bullet** | Fine-grained chunks make citations precise ("this bullet came from *that* line"), and they are what the writer actually reuses. |
| **Retrieve, *then* judge** | Vector similarity alone says "Kubernetes ≈ Docker". The matcher LLM must confirm *direct* evidence, so gaps are honest. |
| **Deterministic anti-hallucination guard** | LLMs love to "improve" metrics. Any number in a bullet that isn't in its cited evidence is rejected in code, not left to another LLM's judgement. |
| **Reflection loop with a cap** | The critic's issues are fed back to the writer verbatim; `MAX_REVISIONS` bounds cost and latency. |
| **Gaps are surfaced, not hidden** | Missing skills go into "Gaps to prepare for", which is useful for interview prep and keeps the application truthful. |
| **Tracker** | Applications, scores and status (drafted → applied → interviewing → offer) live in SQLite, with Markdown export. |

## Evaluation

`backend/eval/dataset.jsonl` has three job descriptions with expected requirements, expected gaps and requirements the
sample profile does satisfy: a strong match (GenAI Engineer), a medium one (Forward Deployed Engineer) and a deliberate
mismatch (ML Platform Engineer).

```bash
cd backend && python -m eval.run
```

| Metric | Meaning |
|---|---|
| Requirement recall | Expected requirements extracted by the analyst |
| Gap recall | Skills the profile lacks that were correctly flagged |
| Coverage recall | Skills the profile has that were correctly marked covered |
| Bullet grounding | Bullets that cite at least one real evidence item |
| Number faithfulness | Bullets whose numbers all appear in the cited evidence |
| Critic approval / avg revisions | Quality gate pass rate and loop count |
| Ranking OK | Matching roles score above the mismatched role |

**Results** (Groq `llama-3.3-70b-versatile`):

| Req. recall | Gap recall | Coverage recall | Grounding | Number faithfulness | Approval | Ranking |
|---|---|---|---|---|---|---|
| _run `python -m eval.run`_ | | | | | | |

## Quick start

```bash
cp backend/.env.example backend/.env       # add GROQ_API_KEY (free: console.groq.com)
docker compose up --build                   # http://localhost:8000
```

Local dev:

```bash
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env
python -m app.ingest                                   # index data/profile
uvicorn app.main:app --reload

cd ../frontend && npm install && npm run dev           # http://localhost:5173
```

**Use your own profile:** replace the files in `backend/data/profile/` (or upload in the *My profile* tab) with your
resume, project notes and achievements. Write each achievement as its own bullet, with real numbers.

Offline mode with no keys: `LLM_PROVIDER=fake EMBEDDINGS_PROVIDER=hash`. Tests: `cd backend && pytest`.

## API

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/applications` | Run the agents on `{job_description}` and save |
| `GET` | `/api/applications`, `/api/applications/{id}` | Tracker list and full result |
| `PATCH` | `/api/applications/{id}` | Update status |
| `GET` | `/api/applications/{id}/export.md` | Markdown export |
| `GET/POST` | `/api/profile` | View and upload profile evidence |
| `GET` | `/api/graph` | Mermaid diagram of the compiled graph |

## Project structure

```
backend/app/agents/graph.py     analyst → Send(matcher × N) → aggregate → writer ⇄ critic
backend/app/agents/prompts.py   agent prompts
backend/app/rag/profile_store.py   resume → evidence items → Chroma
backend/app/db.py               application tracker + markdown export
backend/data/profile/           SAMPLE profile (replace with yours)
backend/data/jobs/              sample job descriptions (fictional companies)
frontend/src/                   New application · Tracker · My profile
```

## Troubleshooting

**Windows: `DLL load failed while importing meteorjson … Application Control policy`**: Smart App Control blocks the
native `meteorjson` module (an `orjson` fork used by recent `langgraph-sdk`). Inside your virtualenv:
```bash
python -c "import pathlib,site; p=pathlib.Path(site.getsitepackages()[-1])/'meteorjson'/'__init__.py'; p.write_text('from orjson import *  # noqa\n')"
```

---

The sample profile and companies are fictional.
