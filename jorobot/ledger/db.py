"""SQLite ledger. ``state.json`` is a read-only projection of this file.

The database is the authoritative store. WAL, foreign keys, and a busy
timeout are set on every connection. Schema changes go through ``_migrate``.
A failed integrity check quarantines the file and imports the last JSON
snapshot. The original snapshot is copied to ``state.json.pre-sqlite``
before the first import and is not overwritten later.
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from ..config import JoroConfig
from .schema import LedgerState, empty_state

SCHEMA_VERSION = 2

_TABLES = ("sessions", "failures", "diagnoses", "steering", "edits")
_ID_FIELD = {
    "sessions": "session_id",
    "failures": "failure_id",
    "diagnoses": "diagnosis_id",
    "steering": "steering_id",
    "edits": "edit_id",
}


def database_path(cfg: JoroConfig) -> Path:
    return cfg.home / "ledger.sqlite"


def connect(cfg: JoroConfig) -> sqlite3.Connection:
    cfg.ensure_dirs()
    conn = sqlite3.connect(database_path(cfg), timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")
    _migrate(conn)
    return conn


def _migrate(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_meta ("
        "id INTEGER PRIMARY KEY CHECK (id = 1), version INTEGER NOT NULL)"
    )
    row = conn.execute("SELECT version FROM schema_meta WHERE id = 1").fetchone()
    version = int(row["version"]) if row else 0
    if version < 1:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                model TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT '',
                transcript_path TEXT NOT NULL DEFAULT '',
                task_ids TEXT NOT NULL DEFAULT '[]',
                body TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS failures (
                failure_id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                model TEXT NOT NULL DEFAULT '',
                task_id TEXT NOT NULL DEFAULT '',
                failure_class TEXT NOT NULL DEFAULT '',
                body TEXT NOT NULL,
                FOREIGN KEY (session_id) REFERENCES sessions(session_id)
                    DEFERRABLE INITIALLY DEFERRED
            );
            CREATE INDEX IF NOT EXISTS idx_failures_session ON failures(session_id);
            CREATE TABLE IF NOT EXISTS diagnoses (
                diagnosis_id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                model TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT '',
                body TEXT NOT NULL,
                FOREIGN KEY (session_id) REFERENCES sessions(session_id)
                    DEFERRABLE INITIALLY DEFERRED
            );
            CREATE TABLE IF NOT EXISTS steering (
                steering_id TEXT PRIMARY KEY,
                model TEXT NOT NULL DEFAULT '',
                active INTEGER NOT NULL DEFAULT 0,
                simulated INTEGER NOT NULL DEFAULT 0,
                body TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_steering_model ON steering(model, active);
            CREATE TABLE IF NOT EXISTS edits (
                edit_id TEXT PRIMARY KEY,
                model TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT '',
                body TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts REAL NOT NULL,
                kind TEXT NOT NULL,
                payload TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS messages (
                message_id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                revision TEXT NOT NULL,
                project_id TEXT NOT NULL DEFAULT '',
                model TEXT NOT NULL DEFAULT '',
                role TEXT NOT NULL DEFAULT '',
                completion_status TEXT NOT NULL DEFAULT '',
                outcome TEXT NOT NULL DEFAULT '',
                user_feedback TEXT NOT NULL DEFAULT '',
                tool_outcome TEXT NOT NULL DEFAULT '',
                resource_usage TEXT NOT NULL DEFAULT '',
                content_hash TEXT NOT NULL DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id);
            CREATE TABLE IF NOT EXISTS session_sync (
                session_id TEXT PRIMARY KEY,
                revision TEXT NOT NULL
            );
            """
        )
        conn.execute(
            "INSERT INTO schema_meta (id, version) VALUES (1, 1) "
            "ON CONFLICT(id) DO UPDATE SET version = 1"
        )
        conn.commit()
        version = 1
    if version < 2:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS memories (
                memory_id TEXT PRIMARY KEY,
                memory_class TEXT NOT NULL,
                project_id TEXT NOT NULL,
                model_scope TEXT NOT NULL DEFAULT '',
                outcome TEXT NOT NULL DEFAULT '',
                confidence REAL NOT NULL DEFAULT 0,
                applicability TEXT NOT NULL DEFAULT '',
                provenance TEXT NOT NULL DEFAULT '{}',
                content TEXT NOT NULL DEFAULT '',
                dedup_key TEXT NOT NULL DEFAULT '',
                contradicts TEXT NOT NULL DEFAULT '',
                expires_at REAL,
                retain_until REAL,
                redacted INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL,
                bytes INTEGER NOT NULL DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS idx_memories_project_class
                ON memories(project_id, memory_class);
            CREATE INDEX IF NOT EXISTS idx_memories_dedup
                ON memories(project_id, dedup_key);
            CREATE INDEX IF NOT EXISTS idx_memories_model
                ON memories(project_id, model_scope);
            CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
                memory_id UNINDEXED,
                content,
                applicability,
                tokenize='porter'
            );
            """
        )
        conn.execute("UPDATE schema_meta SET version = 2 WHERE id = 1")
        conn.commit()


@contextmanager
def _session(cfg: JoroConfig, *, write: bool = False) -> Iterator[sqlite3.Connection]:
    conn = connect(cfg)
    try:
        if write:
            conn.execute("BEGIN")
            conn.execute("PRAGMA defer_foreign_keys=ON")
        yield conn
        if write:
            conn.commit()
    except Exception:
        if write:
            conn.rollback()
        raise
    finally:
        conn.close()


def read_snapshot(cfg: JoroConfig) -> LedgerState:
    state = empty_state()
    with _session(cfg) as conn:
        for key in _TABLES:
            rows = conn.execute(f"SELECT body FROM {_safe(key)} ORDER BY rowid").fetchall()
            state[key] = [_strip(json.loads(row["body"])) for row in rows]
    return state


def write_snapshot(cfg: JoroConfig, state: LedgerState) -> None:
    """Replace the snapshot tables in one transaction, then refresh the projection."""

    with _session(cfg, write=True) as conn:
        for key in ("failures", "diagnoses", "steering", "edits", "sessions"):
            conn.execute(f"DELETE FROM {_safe(key)}")
        for row in state.get("sessions") or []:
            conn.execute(
                "INSERT INTO sessions (session_id, model, created_at, transcript_path, task_ids, body) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    row.get("session_id", ""),
                    row.get("model", ""),
                    row.get("created_at", ""),
                    row.get("transcript_path", ""),
                    json.dumps(row.get("task_ids") or []),
                    json.dumps(row),
                ),
            )
        for row in state.get("failures") or []:
            conn.execute(
                "INSERT INTO failures (failure_id, session_id, model, task_id, failure_class, body) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    row.get("failure_id", ""),
                    row.get("session_id", ""),
                    row.get("model", ""),
                    row.get("task_id", ""),
                    row.get("failure_class", ""),
                    json.dumps(row),
                ),
            )
        for row in state.get("diagnoses") or []:
            conn.execute(
                "INSERT INTO diagnoses (diagnosis_id, session_id, model, created_at, body) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    row.get("diagnosis_id", ""),
                    row.get("session_id", ""),
                    row.get("model", ""),
                    row.get("created_at", ""),
                    json.dumps(row),
                ),
            )
        for row in state.get("steering") or []:
            conn.execute(
                "INSERT INTO steering (steering_id, model, active, simulated, body) VALUES (?, ?, ?, ?, ?)",
                (
                    row.get("steering_id", ""),
                    row.get("model", ""),
                    1 if row.get("active") else 0,
                    1 if row.get("simulated") else 0,
                    json.dumps(row),
                ),
            )
        for row in state.get("edits") or []:
            conn.execute(
                "INSERT INTO edits (edit_id, model, status, body) VALUES (?, ?, ?, ?)",
                (
                    row.get("edit_id", ""),
                    row.get("model", ""),
                    row.get("status", ""),
                    json.dumps(row),
                ),
            )
    _write_projection(cfg, state)


def append_db_event(cfg: JoroConfig, kind: str, payload: dict[str, Any], ts: float) -> None:
    with _session(cfg, write=True) as conn:
        conn.execute(
            "INSERT INTO events (ts, kind, payload) VALUES (?, ?, ?)",
            (ts, kind, json.dumps(payload)),
        )


def recent_events(cfg: JoroConfig, limit: int) -> list[dict[str, Any]]:
    if not database_path(cfg).exists():
        return []
    with _session(cfg) as conn:
        rows = conn.execute(
            "SELECT ts, kind, payload FROM events ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    out = [
        {"ts": row["ts"], "kind": row["kind"], "payload": json.loads(row["payload"])}
        for row in reversed(rows)
    ]
    return out


def database_ready(cfg: JoroConfig) -> bool:
    path = database_path(cfg)
    if not path.exists():
        return False
    try:
        with _session(cfg) as conn:
            row = conn.execute("SELECT version FROM schema_meta WHERE id = 1").fetchone()
        return row is not None and int(row["version"]) >= SCHEMA_VERSION
    except sqlite3.DatabaseError:
        return False


def integrity_ok(cfg: JoroConfig) -> bool:
    try:
        with _session(cfg) as conn:
            row = conn.execute("PRAGMA integrity_check").fetchone()
        return row is not None and row[0] == "ok"
    except sqlite3.DatabaseError:
        return False


def quarantine(cfg: JoroConfig) -> Path | None:
    path = database_path(cfg)
    if not path.exists():
        return None
    broken = path.with_name(f"ledger.sqlite.broken-{int(time.time())}")
    for suffix in ("", "-wal", "-shm"):
        source = Path(str(path) + suffix) if suffix else path
        if source.exists():
            source.rename(broken if suffix == "" else Path(str(broken) + suffix))
    return broken


def session_revision(cfg: JoroConfig, session_id: str) -> str | None:
    if not database_path(cfg).exists():
        return None
    with _session(cfg) as conn:
        row = conn.execute(
            "SELECT revision FROM session_sync WHERE session_id = ?",
            (session_id,),
        ).fetchone()
    return None if row is None else str(row["revision"])


def remember_revision(cfg: JoroConfig, session_id: str, revision: str) -> None:
    with _session(cfg, write=True) as conn:
        conn.execute(
            "INSERT INTO session_sync (session_id, revision) VALUES (?, ?) "
            "ON CONFLICT(session_id) DO UPDATE SET revision = excluded.revision",
            (session_id, revision),
        )


def message_hash(cfg: JoroConfig, message_id: str) -> str | None:
    if not database_path(cfg).exists():
        return None
    with _session(cfg) as conn:
        row = conn.execute(
            "SELECT content_hash FROM messages WHERE message_id = ?",
            (message_id,),
        ).fetchone()
    return None if row is None else str(row["content_hash"])


def upsert_message(cfg: JoroConfig, row: dict[str, str]) -> None:
    with _session(cfg, write=True) as conn:
        conn.execute(
            "INSERT INTO messages (message_id, session_id, revision, project_id, model, role, "
            "completion_status, outcome, user_feedback, tool_outcome, resource_usage, content_hash) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(message_id) DO UPDATE SET "
            "revision = excluded.revision, content_hash = excluded.content_hash, "
            "completion_status = excluded.completion_status, outcome = excluded.outcome, "
            "user_feedback = excluded.user_feedback, tool_outcome = excluded.tool_outcome, "
            "resource_usage = excluded.resource_usage",
            (
                row.get("message_id", ""),
                row.get("session_id", ""),
                row.get("revision", ""),
                row.get("project_id", ""),
                row.get("model", ""),
                row.get("role", ""),
                row.get("completion_status", ""),
                row.get("outcome", ""),
                row.get("user_feedback", ""),
                row.get("tool_outcome", ""),
                row.get("resource_usage", ""),
                row.get("content_hash", ""),
            ),
        )


def preserve_original_snapshot(cfg: JoroConfig) -> None:
    snap = cfg.ledger_snapshot
    if not snap.is_file():
        return
    backup = cfg.home / "state.json.pre-sqlite"
    if backup.exists():
        return
    try:
        payload = json.loads(snap.read_text())
    except (OSError, json.JSONDecodeError):
        return
    if isinstance(payload, dict) and payload.get("_projection"):
        return
    backup.write_bytes(snap.read_bytes())


def _write_projection(cfg: JoroConfig, state: LedgerState) -> None:
    payload = dict(state)
    payload["_projection"] = {"authoritative": "ledger.sqlite", "writable": False}
    text = json.dumps(payload, indent=2)
    tmp = cfg.ledger_snapshot.with_suffix(".json.tmp")
    tmp.write_text(text)
    os.replace(tmp, cfg.ledger_snapshot)


def _strip(row: dict) -> dict:
    row.pop("_projection", None)
    return row


def _safe(name: str) -> str:
    if name not in _TABLES:
        raise ValueError(name)
    return name
