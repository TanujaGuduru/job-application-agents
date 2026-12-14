"""The candidate's experience as a searchable evidence base.

Each resume bullet / paragraph becomes one "evidence" item with its section
(e.g. "Experience: AI Engineer, Brightline Voice Labs") so the writer can only
claim things that are traceable to a specific line of the profile.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path

import chromadb

from app.config import get_settings
from app.rag.embeddings import Embedder, get_embedder

SUPPORTED = {".md", ".txt", ".pdf"}
_HEADING = re.compile(r"^(#{1,4})\s+(.*\S)\s*$")
_BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+(.*)$")


@dataclass
class Evidence:
    id: str
    text: str
    section: str
    source: str
    score: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


def read_text(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader

        return "\n".join(p.extract_text() or "" for p in PdfReader(str(path)).pages)
    return path.read_text(encoding="utf-8")


def parse_profile(text: str, source: str) -> list[Evidence]:
    section = Path(source).stem.replace("_", " ").title()
    items: list[tuple[str, str]] = []
    paragraph: list[str] = []

    def flush() -> None:
        if paragraph:
            items.append((section, " ".join(paragraph)))
            paragraph.clear()

    for raw in text.splitlines():
        line = raw.strip()
        heading = _HEADING.match(line)
        bullet = _BULLET.match(line)
        if not line:
            flush()
        elif heading:
            flush()
            section = heading.group(2)
        elif bullet:
            flush()
            items.append((section, bullet.group(1).strip()))
        else:
            paragraph.append(line)
    flush()

    out = []
    for sec, body in items:
        if len(body) < 15 or body.lower().startswith("replace the files"):
            continue
        eid = hashlib.sha1(f"{source}|{sec}|{body}".encode()).hexdigest()[:10]
        out.append(Evidence(id=eid, text=body, section=sec, source=source))
    return out


class ProfileStore:
    def __init__(self, path: Path, collection: str, embedder: Embedder):
        self._client = chromadb.PersistentClient(path=str(path))
        self._col = self._client.get_or_create_collection(collection, configuration={"hnsw": {"space": "cosine"}})
        self._embedder = embedder

    def add(self, items: list[Evidence]) -> int:
        if items:
            self._col.upsert(
                ids=[e.id for e in items],
                documents=[e.text for e in items],
                embeddings=self._embedder.embed_documents([f"{e.section}: {e.text}" for e in items]),
                metadatas=[{"section": e.section, "source": e.source} for e in items],
            )
        return len(items)

    def search(self, query: str, k: int = 3) -> list[Evidence]:
        n = self._col.count()
        if not n:
            return []
        res = self._col.query(
            query_embeddings=[self._embedder.embed_query(query)],
            n_results=min(k, n),
            include=["documents", "metadatas", "distances"],
        )
        return [
            Evidence(id=i, text=d, section=m["section"], source=m["source"], score=round(1 - dist, 4))
            for i, d, m, dist in zip(
                res["ids"][0], res["documents"][0], res["metadatas"][0], res["distances"][0], strict=True
            )
        ]

    def all(self) -> list[Evidence]:
        res = self._col.get(include=["documents", "metadatas"])
        return [
            Evidence(id=i, text=d, section=m["section"], source=m["source"])
            for i, d, m in zip(res["ids"], res["documents"], res["metadatas"], strict=True)
        ]

    def get(self, ids: list[str]) -> list[Evidence]:
        if not ids:
            return []
        res = self._col.get(ids=ids, include=["documents", "metadatas"])
        return [
            Evidence(id=i, text=d, section=m["section"], source=m["source"])
            for i, d, m in zip(res["ids"], res["documents"], res["metadatas"], strict=True)
        ]

    def count(self) -> int:
        return self._col.count()

    def reset(self) -> None:
        # delete records instead of dropping the collection (keeps the HNSW index consistent)
        ids = self._col.get(include=[])["ids"]
        for i in range(0, len(ids), 500):
            self._col.delete(ids=ids[i : i + 500])


@lru_cache
def get_profile_store() -> ProfileStore:
    s = get_settings()
    return ProfileStore(s.chroma_dir, s.collection_name, get_embedder())


def ingest_profile(reset: bool = True) -> int:
    s = get_settings()
    store = get_profile_store()
    if reset:
        store.reset()
    items: list[Evidence] = []
    for path in sorted(s.profile_dir.glob("*")):
        if path.is_file() and path.suffix.lower() in SUPPORTED:
            items.extend(parse_profile(read_text(path), path.name))
    return store.add(items)
