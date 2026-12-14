"""SQLite application tracker."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

STATUSES = ("drafted", "applied", "interviewing", "offer", "rejected")

SCHEMA = """
CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    role_title TEXT,
    company TEXT,
    match_score REAL,
    status TEXT NOT NULL DEFAULT 'drafted',
    job_description TEXT NOT NULL,
    result TEXT NOT NULL
);
"""


class Applications:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with self._conn() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def create(self, jd: str, result: dict) -> int:
        a = result.get("analysis", {})
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO applications (created_at, role_title, company, match_score, job_description, result) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    datetime.now(UTC).isoformat(timespec="seconds"),
                    a.get("role_title"),
                    a.get("company"),
                    result.get("match_score"),
                    jd,
                    json.dumps(result),
                ),
            )
            return int(cur.lastrowid)

    def list(self) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT id, created_at, role_title, company, match_score, status FROM applications ORDER BY id DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def get(self, app_id: int) -> dict | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
        if not row:
            return None
        return {**{k: row[k] for k in row.keys() if k != "result"}, **json.loads(row["result"])}

    def set_status(self, app_id: int, status: str) -> bool:
        with self._conn() as c:
            return c.execute("UPDATE applications SET status = ? WHERE id = ?", (status, app_id)).rowcount > 0

    def delete(self, app_id: int) -> bool:
        with self._conn() as c:
            return c.execute("DELETE FROM applications WHERE id = ?", (app_id,)).rowcount > 0


def to_markdown(app: dict) -> str:
    a, d = app["analysis"], app["draft"]
    lines = [
        f"# {a.get('role_title')} at {a.get('company')}",
        "",
        f"**Match score:** {app['match_score']:.0%}",
        "",
        "## Tailored resume bullets",
        "",
        *[f"- {b['text']}" for b in d["bullets"]],
        "",
        "## Cover note",
        "",
        d["cover_note"],
        "",
        "## Requirement coverage",
        "",
        *[f"- {'✅' if m['covered'] else '❌'} {m['requirement']} ({m['kind']})" for m in app["matches"]],
    ]
    if app["gaps"]:
        lines += ["", "## Gaps to prepare for", "", *[f"- {g}" for g in app["gaps"]]]
    return "\n".join(lines) + "\n"
