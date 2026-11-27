"""Persistent job state and atomic publication into the visual gallery."""

import json
import os
import re
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(
    os.environ.get(
        "LABORATORIO_DB",
        Path.home() / ".local" / "share" / "model-router" / "laboratorio" / "jobs.sqlite",
    )
)
GALLERY_DIR = Path(__file__).resolve().parent / "static" / "generacion"

_SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_ALLOWED_SUFFIXES = {".png", ".mp4"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                engine TEXT NOT NULL,
                brief TEXT NOT NULL,
                status TEXT NOT NULL,
                plan TEXT NOT NULL,
                artifact TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )"""
        )


def create_job(job_id: str, engine: str, brief: str, plan: list[str] | None = None) -> None:
    init_db()
    stamp = _now()
    with _connect() as conn:
        conn.execute(
            "INSERT INTO jobs (id, engine, brief, status, plan, artifact, created_at, updated_at)"
            " VALUES (?, ?, ?, 'queued', ?, NULL, ?, ?)",
            (job_id, engine, brief, json.dumps(plan or []), stamp, stamp),
        )


def update_job(job_id: str, status: str, artifact: str | None = None) -> None:
    init_db()
    with _connect() as conn:
        if artifact is None:
            conn.execute(
                "UPDATE jobs SET status = ?, updated_at = ? WHERE id = ?",
                (status, _now(), job_id),
            )
        else:
            conn.execute(
                "UPDATE jobs SET status = ?, artifact = ?, updated_at = ? WHERE id = ?",
                (status, artifact, _now(), job_id),
            )


def list_jobs(limit: int = 50) -> list[dict]:
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["plan"] = json.loads(item["plan"] or "[]")
        result.append(item)
    return result


def publish_artifact(source: Path, name: str) -> str:
    """Copy a finished artifact into the gallery with an atomic rename.

    Only flat, sanitized .png/.mp4 names are accepted. The temporary file starts
    with a dot so the gallery's filesystem scan never sees a half-written clip.
    """
    path = Path(name)
    if path.is_absolute() or ".." in path.parts or path.name != name:
        raise ValueError("nombre de artefacto inválido")
    if not _SAFE_NAME.match(name) or path.suffix.lower() not in _ALLOWED_SUFFIXES:
        raise ValueError("solo se permiten nombres .png o .mp4 simples")

    source_path = Path(source)
    if not source_path.is_file():
        raise ValueError("el artefacto de origen no existe")

    GALLERY_DIR.mkdir(parents=True, exist_ok=True)
    tmp_name = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=GALLERY_DIR, prefix=".lab-", suffix=path.suffix, delete=False
        ) as tmp:
            tmp_name = tmp.name
            tmp.write(source_path.read_bytes())
        Path(tmp_name).chmod(0o644)
        os.replace(tmp_name, GALLERY_DIR / name)
    except Exception:
        if tmp_name:
            Path(tmp_name).unlink(missing_ok=True)
        raise
    return name
