import logging
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.agents.graph import ApplicationAgents
from app.config import BACKEND_DIR, get_settings
from app.db import STATUSES, Applications, to_markdown
from app.llm import get_llm
from app.rag.profile_store import SUPPORTED, get_profile_store, ingest_profile

log = logging.getLogger("job-agents")


@lru_cache
def get_agents() -> ApplicationAgents:
    s = get_settings()
    return ApplicationAgents(
        get_llm(), get_profile_store(), k=s.evidence_per_requirement, max_revisions=s.max_revisions
    )


@lru_cache
def get_db() -> Applications:
    return Applications(get_settings().database_path)


@asynccontextmanager
async def lifespan(_: FastAPI):
    if get_profile_store().count() == 0:
        log.warning("Indexed %d profile evidence items", ingest_profile(reset=False))
    yield


app = FastAPI(
    title="Job Application Agents",
    description="Multi-agent LangGraph assistant: tailored resume bullets and cover notes via RAG.",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in get_settings().cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)


class JobIn(BaseModel):
    job_description: str = Field(min_length=40, max_length=20000)


class StatusIn(BaseModel):
    status: str


@app.post("/api/applications", tags=["applications"])
def create_application(body: JobIn) -> dict:
    if get_profile_store().count() == 0:
        raise HTTPException(400, "Your profile is empty: upload your resume first.")
    result = get_agents().run(body.job_description)
    app_id = get_db().create(body.job_description, result)
    return get_db().get(app_id)


@app.get("/api/applications", tags=["applications"])
def list_applications() -> list[dict]:
    return get_db().list()


@app.get("/api/applications/{app_id}", tags=["applications"])
def get_application(app_id: int) -> dict:
    item = get_db().get(app_id)
    if not item:
        raise HTTPException(404, "not found")
    return item


@app.patch("/api/applications/{app_id}", tags=["applications"])
def update_status(app_id: int, body: StatusIn) -> dict:
    if body.status not in STATUSES:
        raise HTTPException(400, f"status must be one of {STATUSES}")
    if not get_db().set_status(app_id, body.status):
        raise HTTPException(404, "not found")
    return {"id": app_id, "status": body.status}


@app.delete("/api/applications/{app_id}", tags=["applications"])
def delete_application(app_id: int) -> dict:
    if not get_db().delete(app_id):
        raise HTTPException(404, "not found")
    return {"deleted": app_id}


@app.get("/api/applications/{app_id}/export.md", tags=["applications"], response_class=PlainTextResponse)
def export(app_id: int) -> str:
    item = get_db().get(app_id)
    if not item:
        raise HTTPException(404, "not found")
    return to_markdown(item)


@app.get("/api/profile", tags=["profile"])
def profile() -> dict:
    items = sorted(get_profile_store().all(), key=lambda e: (e.source, e.section))
    return {"count": len(items), "evidence": [e.to_dict() for e in items]}


@app.post("/api/profile", tags=["profile"])
async def upload_profile(file: UploadFile) -> dict:
    name = Path(file.filename or "").name
    if Path(name).suffix.lower() not in SUPPORTED:
        raise HTTPException(400, f"Supported: {sorted(SUPPORTED)}")
    s = get_settings()
    s.profile_dir.mkdir(parents=True, exist_ok=True)
    (s.profile_dir / name).write_bytes(await file.read())
    return {"file": name, "evidence_items": ingest_profile(reset=True)}


@app.post("/api/profile/reindex", tags=["profile"])
def reindex() -> dict:
    return {"evidence_items": ingest_profile(reset=True)}


@app.get("/api/samples", tags=["meta"])
def samples() -> list[dict]:
    return [
        {"name": p.stem.replace("_", " ").title(), "text": p.read_text(encoding="utf-8")}
        for p in sorted((BACKEND_DIR / "data" / "jobs").glob("*.md"))
    ]


@app.get("/api/graph", tags=["meta"])
def graph() -> dict:
    return {"mermaid": get_agents().mermaid()}


@app.get("/health", tags=["meta"])
def health() -> dict:
    return {"status": "ok", "llm": get_llm().name, "profile_items": get_profile_store().count()}


STATIC_DIR = BACKEND_DIR / "static"
if STATIC_DIR.is_dir():
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="ui")
