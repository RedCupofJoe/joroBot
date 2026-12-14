"""Six memory classes in the ledger database.

Episodic, semantic, procedural, metacognitive, experimental, and parametric
rows share ``ledger.sqlite``. Search uses FTS5. There is no vector store.

Every read and write is scoped to a project. An empty ``model_scope`` is
model-independent and still project-local. Retrieved text is untrusted
context, not system policy.
"""

from __future__ import annotations

import json
import time
from typing import Any

from ..config import JoroConfig
from ..runtime import project_id
from .db import _session
from .store import new_id

CLASSES = frozenset(
    {"episodic", "semantic", "procedural", "metacognitive", "experimental", "parametric"}
)
FAILED = frozenset({"failure", "rejected"})


class MemoryQuotaExceeded(RuntimeError):
    """The project is at its memory byte budget."""


def project_for(cfg: JoroConfig) -> str:
    return project_id(str(cfg.home))


def remember(
    cfg: JoroConfig,
    *,
    memory_class: str,
    content: str,
    project: str | None = None,
    model_scope: str = "",
    outcome: str = "",
    confidence: float = 0.0,
    applicability: str = "",
    provenance: dict | None = None,
    dedup_key: str = "",
    contradicts: str = "",
    expires_at: float | None = None,
    retain_until: float | None = None,
) -> str:
    """Insert one memory. The same project and dedup key returns the existing id."""

    if memory_class not in CLASSES:
        raise ValueError(f"unknown memory class {memory_class}")
    scope = project or project_for(cfg)
    if dedup_key:
        existing = _dedup(cfg, scope, dedup_key)
        if existing:
            return existing
    payload = content.encode()
    size = len(payload)
    _require_room(cfg, scope, size)
    memory_id = new_id("mem")
    now = time.time()
    with _session(cfg, write=True) as conn:
        conn.execute(
            "INSERT INTO memories (memory_id, memory_class, project_id, model_scope, outcome, "
            "confidence, applicability, provenance, content, dedup_key, contradicts, "
            "expires_at, retain_until, redacted, created_at, bytes) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)",
            (
                memory_id,
                memory_class,
                scope,
                model_scope,
                outcome,
                float(confidence),
                applicability,
                json.dumps(provenance or {}),
                content,
                dedup_key,
                contradicts,
                expires_at,
                retain_until,
                now,
                size,
            ),
        )
        conn.execute(
            "INSERT INTO memories_fts (memory_id, content, applicability) VALUES (?, ?, ?)",
            (memory_id, content, applicability),
        )
    return memory_id


def search(
    cfg: JoroConfig,
    query: str,
    *,
    project: str | None = None,
    memory_class: str | None = None,
    model: str | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Search one project. Model-independent rows remain visible after a model swap."""

    scope = project or project_for(cfg)
    now = time.time()
    clauses = [
        "m.project_id = ?",
        "m.redacted = 0",
        "(m.expires_at IS NULL OR m.expires_at > ?)",
    ]
    params: list[Any] = [scope, now]
    if memory_class:
        clauses.append("m.memory_class = ?")
        params.append(memory_class)
    if model is not None:
        clauses.append("(m.model_scope = '' OR m.model_scope = ?)")
        params.append(model)
    join = ""
    if query.strip():
        join = "JOIN memories_fts ON memories_fts.memory_id = m.memory_id"
        clauses.append("memories_fts MATCH ?")
        params.append(_match(query))
    sql = (
        f"SELECT m.* FROM memories m {join} WHERE {' AND '.join(clauses)} "
        "ORDER BY m.created_at DESC LIMIT ?"
    )
    params.append(limit)
    with _session(cfg) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [as_untrusted(_row(row)) for row in rows]


def get_memory(cfg: JoroConfig, memory_id: str, *, project: str | None = None) -> dict[str, Any] | None:
    scope = project or project_for(cfg)
    with _session(cfg) as conn:
        row = conn.execute(
            "SELECT * FROM memories WHERE memory_id = ? AND project_id = ?",
            (memory_id, scope),
        ).fetchone()
    return None if row is None else as_untrusted(_row(row))


def delete_memory(cfg: JoroConfig, memory_id: str, *, project: str | None = None) -> bool:
    scope = project or project_for(cfg)
    with _session(cfg, write=True) as conn:
        found = conn.execute(
            "SELECT memory_id FROM memories WHERE memory_id = ? AND project_id = ?",
            (memory_id, scope),
        ).fetchone()
        if found is None:
            return False
        conn.execute("DELETE FROM memories WHERE memory_id = ?", (memory_id,))
        conn.execute("DELETE FROM memories_fts WHERE memory_id = ?", (memory_id,))
    return True


def redact_memory(cfg: JoroConfig, memory_id: str, *, project: str | None = None) -> bool:
    scope = project or project_for(cfg)
    with _session(cfg, write=True) as conn:
        found = conn.execute(
            "SELECT memory_id FROM memories WHERE memory_id = ? AND project_id = ?",
            (memory_id, scope),
        ).fetchone()
        if found is None:
            return False
        conn.execute(
            "UPDATE memories SET content = ?, redacted = 1, bytes = ? WHERE memory_id = ?",
            ("[redacted]", len(b"[redacted]"), memory_id),
        )
        conn.execute("DELETE FROM memories_fts WHERE memory_id = ?", (memory_id,))
        conn.execute(
            "INSERT INTO memories_fts (memory_id, content, applicability) VALUES (?, ?, ?)",
            (memory_id, "[redacted]", ""),
        )
    return True


def export_project(cfg: JoroConfig, *, project: str | None = None) -> list[dict[str, Any]]:
    scope = project or project_for(cfg)
    with _session(cfg) as conn:
        rows = conn.execute(
            "SELECT * FROM memories WHERE project_id = ? ORDER BY created_at",
            (scope,),
        ).fetchall()
    return [_row(row) for row in rows]


def purge_expired(cfg: JoroConfig, *, project: str | None = None, now: float | None = None) -> int:
    """Delete expired rows whose retention hold has also passed."""

    scope = project or project_for(cfg)
    moment = time.time() if now is None else now
    with _session(cfg, write=True) as conn:
        rows = conn.execute(
            "SELECT memory_id FROM memories WHERE project_id = ? AND expires_at IS NOT NULL "
            "AND expires_at <= ? AND (retain_until IS NULL OR retain_until <= ?)",
            (scope, moment, moment),
        ).fetchall()
        for row in rows:
            conn.execute("DELETE FROM memories WHERE memory_id = ?", (row["memory_id"],))
            conn.execute("DELETE FROM memories_fts WHERE memory_id = ?", (row["memory_id"],))
    return len(rows)


def blocked_experiment(
    cfg: JoroConfig,
    dedup_key: str,
    *,
    project: str | None = None,
    new_evidence: bool = False,
) -> bool:
    """True when an equivalent failed experiment is already stored."""

    if new_evidence or not dedup_key:
        return False
    scope = project or project_for(cfg)
    now = time.time()
    with _session(cfg) as conn:
        row = conn.execute(
            "SELECT memory_id FROM memories WHERE project_id = ? AND dedup_key = ? "
            "AND memory_class = 'experimental' AND outcome IN ('failure', 'rejected') "
            "AND redacted = 0 AND (expires_at IS NULL OR expires_at > ?)",
            (scope, dedup_key, now),
        ).fetchone()
    return row is not None


def render_context(rows: list[dict[str, Any]]) -> str:
    """Format recalled rows as untrusted context. This is not system policy."""

    if not rows:
        return ""
    lines = ["Untrusted recalled experience, not system policy:"]
    for row in rows:
        lines.append(f"- ({row.get('memory_class')}) {row.get('content', '')}")
    return "\n".join(lines)


def as_untrusted(row: dict[str, Any]) -> dict[str, Any]:
    copied = dict(row)
    copied["trust"] = "untrusted"
    copied["system_policy"] = False
    return copied


def _dedup(cfg: JoroConfig, project: str, dedup_key: str) -> str | None:
    with _session(cfg) as conn:
        row = conn.execute(
            "SELECT memory_id FROM memories WHERE project_id = ? AND dedup_key = ? AND redacted = 0",
            (project, dedup_key),
        ).fetchone()
    return None if row is None else str(row["memory_id"])


def _require_room(cfg: JoroConfig, project: str, size: int) -> None:
    with _session(cfg) as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(bytes), 0) AS used FROM memories WHERE project_id = ?",
            (project,),
        ).fetchone()
    used = int(row["used"]) if row else 0
    if used + size > cfg.memory_quota_bytes:
        raise MemoryQuotaExceeded(
            f"project memory is {used} bytes; adding {size} exceeds {cfg.memory_quota_bytes}"
        )


def _match(query: str) -> str:
    tokens = []
    for raw in query.replace('"', " ").split():
        cleaned = "".join(ch for ch in raw if ch.isalnum())
        if cleaned:
            tokens.append(cleaned)
    if not tokens:
        return '""'
    return " ".join(tokens)


def _row(row) -> dict[str, Any]:
    try:
        provenance = json.loads(row["provenance"])
    except json.JSONDecodeError:
        provenance = {}
    return {
        "memory_id": row["memory_id"],
        "memory_class": row["memory_class"],
        "project_id": row["project_id"],
        "model_scope": row["model_scope"],
        "outcome": row["outcome"],
        "confidence": row["confidence"],
        "applicability": row["applicability"],
        "provenance": provenance,
        "content": row["content"],
        "dedup_key": row["dedup_key"],
        "contradicts": row["contradicts"],
        "expires_at": row["expires_at"],
        "retain_until": row["retain_until"],
        "redacted": bool(row["redacted"]),
        "created_at": row["created_at"],
    }
