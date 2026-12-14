"""Persistence for the ledger.

``ledger.sqlite`` is authoritative. ``state.json`` is rewritten from it as a
read-only projection for the plugin and the console. ``ledger.jsonl`` is an
export of the audit events. Nodes still mutate an in-memory snapshot and
``save_state`` writes it once.

Do not hand-edit ``state.json``. The next save replaces that projection.
"""

from __future__ import annotations

import json
import secrets
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from ..config import JoroConfig
from . import db
from .schema import LedgerState, empty_state

_io_lock = threading.Lock()
_id_lock = threading.Lock()
_issued: set[str] = set()

_ID_FIELDS = (
    ("sessions", "session_id"),
    ("failures", "failure_id"),
    ("diagnoses", "diagnosis_id"),
    ("steering", "steering_id"),
    ("edits", "edit_id"),
)


def load_state(cfg: JoroConfig) -> LedgerState:
    """Return the ledger from SQLite, importing ``state.json`` the first time.

    A truncated JSON file still raises ``json.JSONDecodeError``. A database
    that fails ``integrity_check`` is quarantined and the JSON snapshot is
    imported again. The pre-import copy is ``state.json.pre-sqlite``.
    """
    if db.database_path(cfg).exists():
        if not db.integrity_ok(cfg):
            db.quarantine(cfg)
        elif db.database_ready(cfg):
            return db.read_snapshot(cfg)
    snap = cfg.ledger_snapshot
    if not snap.exists():
        return empty_state()
    data = json.loads(snap.read_text())
    if isinstance(data, dict):
        data.pop("_projection", None)
    db.preserve_original_snapshot(cfg)
    try:
        db.write_snapshot(cfg, data)
    except sqlite3.DatabaseError:
        db.quarantine(cfg)
        db.write_snapshot(cfg, data)
    return data  # type: ignore[no-any-return]


def assert_unique_ids(state: LedgerState) -> None:
    """Reject a snapshot that reuses an identifier."""

    seen: set[str] = set()
    for key, field_name in _ID_FIELDS:
        rows = state.get(key) or []
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            ident = str(row.get(field_name) or "")
            if not ident:
                continue
            if ident in seen:
                raise ValueError(f"duplicate ledger id {ident}")
            seen.add(ident)


def save_state(cfg: JoroConfig, state: LedgerState) -> None:
    """Commit ``state`` to SQLite and refresh the JSON projection."""
    assert_unique_ids(state)
    cfg.ensure_dirs()
    with _io_lock:
        db.write_snapshot(cfg, state)


def append_event(cfg: JoroConfig, kind: str, payload: dict[str, Any]) -> None:
    """Append one JSON object to ``ledger.jsonl``.

    ``kind`` is a short name (``steering_decision``, ``edit_decision``,
    ``idle_session``, ``harvest``). ``payload`` must be JSON-serializable.
    This does not write ``state.json``.
    """
    cfg.ensure_dirs()
    event = {"ts": time.time(), "kind": kind, "payload": payload}
    line = json.dumps(event) + "\n"
    with _io_lock:
        db.append_db_event(cfg, kind, payload, event["ts"])
        with cfg.ledger_events.open("a") as fh:
            fh.write(line)


def replay_events(cfg: JoroConfig, limit: int = 20) -> list[dict[str, Any]]:
    """Return the last ``limit`` audit events, oldest of that window first."""
    if db.database_ready(cfg):
        return db.recent_events(cfg, limit)
    if not cfg.ledger_events.exists():
        return []
    lines = cfg.ledger_events.read_text().strip().splitlines()
    return [json.loads(ln) for ln in lines[-limit:]]


def new_id(prefix: str) -> str:
    """``prefix_`` plus 16 hex characters from ``secrets``.

    Allocation is serialized in-process. ``save_state`` rejects a snapshot
    that still contains a repeated id.
    """

    with _id_lock:
        for _ in range(8):
            ident = f"{prefix}_{secrets.token_hex(8)}"
            if ident not in _issued:
                _issued.add(ident)
                return ident
    raise RuntimeError("could not allocate a unique id")


def transcript_path(cfg: JoroConfig, session_id: str) -> Path:
    """Path of the practice-session JSONL file. Does not write it.

    The ``.json`` suffix is historical. Practice transcripts are one JSON
    object per line. Plugin snapshots are a single JSON object and use the
    OpenChamber session id as the filename. Harvest skips files that are not
    one JSON object, which is how these two writers share a directory.
    """
    cfg.ensure_dirs()
    return cfg.transcripts / f"{session_id}.json"
