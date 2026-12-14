"""Harvest OpenChamber session snapshots (written by the joroBot plugin)
into the ledger.

The plugin snapshots every live session to data/transcripts/<sessionID>.json
on each model dispatch. Harvest converts new snapshots into SessionRecords
and FailureRecords. Repetition is detected by the mechanical classifier.
Other failure classes come from the model judge (the worker, asked with a
fixed seed) when the endpoint is a real model. The fake backend is skipped:
its replies are a calibrated demo, not a judgment of someone else's chat.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from ..config import JoroConfig
from ..eval.behaviors import detect_repetition
from ..ledger import db
from ..ledger.permissions import is_simulation
from ..ledger.schema import FailureRecord, SessionRecord
from ..ledger.store import append_event, load_state, new_id, save_state
from ..runtime import project_id

IDLE_AGENT = "jorobot-idle"


def _snapshot_dir(cfg: JoroConfig) -> Path:
    return cfg.transcripts


def harvest(cfg: JoroConfig, state=None, endpoint=None) -> dict[str, int]:
    """Ingest plugin snapshots the ledger has not seen.

    A snapshot is skipped when its revision matches the last ingest, or when
    its ``model`` field is set and differs from ``cfg.model``. Messages that
    are already stored under the same content hash are not classified again.
    ``jorobot-idle`` transcripts are internal learning activity and are
    ignored. A new message in an existing session is still ingested.

    Pass the idle session's ``state`` so this mutation is the one
    ``run_idle_session`` saves. Called with no state, harvest loads and
    saves itself.

    Returns ``sessions``, ``failures``, ``judged``, and ``failure_counts``.
    ``failure_counts`` is what ``node_diagnose`` adds to the proposal. A
    malformed snapshot is skipped and retried next harvest.
    """
    if not is_simulation(cfg) and not cfg.allow_transcripts:
        return {"sessions": 0, "failures": 0, "judged": 0, "failure_counts": {}}
    cfg.ensure_dirs()
    owns_state = state is None
    if owns_state:
        state = load_state(cfg)
    known = {s["session_id"] for s in state["sessions"]}
    use_model = _judge_live_chats(cfg, endpoint)

    n_sessions = n_failures = n_judged = 0
    class_counts: dict[str, int] = {}
    scope = project_id(str(cfg.home))
    for snap in sorted(_snapshot_dir(cfg).glob("*.json")):
        oc_id = f"oc_{snap.stem}"
        try:
            data = json.loads(snap.read_text())
        except (json.JSONDecodeError, OSError):
            continue  # snapshot mid-write; picked up next harvest
        if data.get("agent") == IDLE_AGENT:
            continue
        if _private_session(cfg, snap.stem):
            continue

        # Leave another model's transcript for that model's idle session.
        snap_model = data.get("model") or ""
        if snap_model and snap_model != cfg.model:
            continue

        prepared = [_prepare_message(oc_id, message, index) for index, message in enumerate(data.get("messages") or [])]
        revision = _transcript_revision(prepared)
        if db.session_revision(cfg, oc_id) == revision:
            continue

        if oc_id not in known:
            record = {
                "session_id": oc_id,
                "model": data.get("model") or cfg.model,
                "created_at": _fmt(data.get("updated_at")),
                "transcript_path": str(snap),
                "task_ids": [],
            }
            state["sessions"].append(record)
            known.add(oc_id)
            n_sessions += 1
        else:
            record = next(row for row in state["sessions"] if row["session_id"] == oc_id)

        last_user = ""
        for msg in prepared:
            role = msg["role"]
            text = msg["text"]
            seen = db.message_hash(cfg, msg["message_id"])
            if seen == msg["content_hash"]:
                if role == "user":
                    last_user = text
                continue
            db.upsert_message(
                cfg,
                {
                    "message_id": msg["message_id"],
                    "session_id": oc_id,
                    "revision": revision,
                    "project_id": scope,
                    "model": snap_model or cfg.model,
                    "role": role,
                    "completion_status": msg["completion_status"],
                    "outcome": msg["outcome"],
                    "user_feedback": msg["user_feedback"],
                    "tool_outcome": msg["tool_outcome"],
                    "resource_usage": msg["resource_usage"],
                    "content_hash": msg["content_hash"],
                },
            )
            if role == "user":
                last_user = text
                continue
            if role != "assistant" or not text:
                continue
            if detect_repetition(text):
                _add_failure(state, record, "repetition", text, "tail-repetition classifier on live chat answer")
                class_counts["repetition"] = class_counts.get("repetition", 0) + 1
                n_failures += 1
                continue
            if not use_model or n_judged >= cfg.chat_judge_limit:
                continue
            n_judged += 1
            try:
                from ..eval.chat_judge import judge_exchange

                verdict = judge_exchange(endpoint, last_user, text, seed=cfg.seed)
            except Exception:
                verdict = None
            if verdict is None:
                continue
            failure_class, evidence = verdict
            _add_failure(state, record, failure_class, text, evidence or "model judge on live chat answer")
            class_counts[failure_class] = class_counts.get(failure_class, 0) + 1
            n_failures += 1
        db.remember_revision(cfg, oc_id, revision)

    summary = {
        "sessions": n_sessions,
        "failures": n_failures,
        "judged": n_judged,
        "failure_counts": class_counts,
    }
    if n_sessions or n_failures:
        if owns_state:
            save_state(cfg, state)
        append_event(
            cfg,
            "harvest",
            {"sessions": n_sessions, "failures": n_failures, "judged": n_judged},
        )
    return summary


def _private_session(cfg: JoroConfig, session_id: str) -> bool:
    path = cfg.home / "private_sessions.json"
    if not path.is_file():
        return False
    try:
        payload = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return False
    ids = payload.get("ids") if isinstance(payload, dict) else None
    return isinstance(ids, list) and session_id in ids


def _prepare_message(session_id: str, message: dict, index: int) -> dict[str, str]:
    role = str(message.get("role") or "unknown")
    text = str(message.get("text") or "")
    completion = str(message.get("completion") or message.get("finish") or ("complete" if text else "incomplete"))
    outcome = str(message.get("outcome") or "")
    feedback = str(message.get("feedback") or "")
    tool = message.get("tool")
    usage = message.get("usage") if message.get("usage") is not None else message.get("tokens")
    content_hash = hashlib.sha256(f"{role}\n{text}\n{completion}\n{outcome}".encode()).hexdigest()[:16]
    if message.get("id"):
        message_id = str(message["id"])
    else:
        message_id = "m_" + hashlib.sha256(f"{session_id}:{index}:{role}:{text}".encode()).hexdigest()[:16]
    return {
        "message_id": message_id,
        "role": role,
        "text": text,
        "completion_status": completion,
        "outcome": outcome,
        "user_feedback": feedback,
        "tool_outcome": json.dumps(tool) if tool is not None else "",
        "resource_usage": json.dumps(usage) if usage is not None else "",
        "content_hash": content_hash,
    }


def _transcript_revision(messages: list[dict[str, str]]) -> str:
    blob = json.dumps(
        [{"id": row["message_id"], "hash": row["content_hash"]} for row in messages],
        separators=(",", ":"),
    )
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


def _judge_live_chats(cfg: JoroConfig, endpoint) -> bool:
    if endpoint is None or not cfg.grade_live_chats or not cfg.allow_api_eval:
        return False
    # The fake backend's text is the offline demo, not a grade of a chat.
    return getattr(endpoint, "name", "") != "fake"


def _add_failure(state, record: SessionRecord, failure_class: str, text: str, evidence: str) -> None:
    failure: FailureRecord = {
        "failure_id": new_id("fail"),
        "session_id": record["session_id"],
        "model": record["model"],
        "task_id": "chat",
        "failure_class": failure_class,
        "excerpt": text[-200:],
        "evidence": evidence,
    }
    state["failures"].append(failure)


def _fmt(ts: float | None) -> str:
    import time

    if not ts:
        return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime())
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(ts))
