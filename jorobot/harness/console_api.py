"""JSON views for the PatternFly console.

Responses are bounded. Missing measurements are null, not zero. Simulated
rows stay marked. Approval and rollback record an operator action; they do
not raise resource limits or skip compatibility checks.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import JoroConfig
from ..idle.cycle import request_cancel, resource_plan
from ..ledger.memory import delete_memory, export_project, search
from ..rewriter.deploy import rollback_deployed

PAGE_MAX = 50


def _limit(value: str | None) -> int:
    try:
        parsed = int(value or "20")
    except ValueError:
        parsed = 20
    return max(1, min(parsed, PAGE_MAX))


def _read_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _state(home: Path) -> dict:
    return _read_json(home / "state.json")


def _cfg(home: Path) -> JoroConfig:
    return JoroConfig(home=home)


def overview(home: Path) -> dict[str, Any]:
    runtime = _read_json(home / "runtime.json")
    cycle = _read_json(home / "run" / "cycle.json")
    state = _state(home)
    steering = [row for row in state.get("steering") or [] if isinstance(row, dict)]
    edits = [row for row in state.get("edits") or [] if isinstance(row, dict)]
    recent = []
    for row in steering[-8:]:
        recent.append(
            {
                "kind": "steering",
                "id": row.get("steering_id"),
                "summary": str(row.get("text") or "")[:180],
                "simulated": bool(row.get("simulated")),
                "status": row.get("promotion_status") or ("active" if row.get("active") else "withdrawn"),
            }
        )
    outstanding = [
        item["id"]
        for item in recent
        if item["status"] in {"deferred", "human_approval_required", "experimental"}
    ]
    return {
        "deployment_mode": runtime.get("deployment_mode") or "unknown",
        "project_id": runtime.get("project_id") or "",
        "model": runtime.get("model_identity") or "",
        "learning_status": cycle.get("status") or "unavailable",
        "sleep_cycle": cycle.get("status") or "unavailable",
        "last_evaluation": _last_summary(state),
        "deployed_adapter": _deployed(home),
        "resources": resource_plan(_profile()),
        "interventions": recent,
        "validation_outstanding": outstanding,
        "simulated_present": any(item["simulated"] for item in recent) or any(
            row.get("simulated") for row in edits
        ),
    }


def memory_page(home: Path, query: str, memory_class: str, limit: int) -> dict[str, Any]:
    rows = search(
        _cfg(home),
        query,
        memory_class=memory_class or None,
        limit=_limit(str(limit)),
    )
    return {"rows": [_public_memory(row) for row in rows], "limit": _limit(str(limit))}


def delete_memory_row(home: Path, memory_id: str) -> bool:
    return delete_memory(_cfg(home), memory_id)


def memory_export(home: Path) -> dict[str, Any]:
    rows = export_project(_cfg(home))[:PAGE_MAX]
    return {"rows": [_public_memory(row) for row in rows]}


def experiments(home: Path, limit: int) -> dict[str, Any]:
    state = _state(home)
    approvals = _read_json(home / "approvals.json")
    rows = []
    for row in (state.get("edits") or [])[-_limit(str(limit)) :]:
        if not isinstance(row, dict):
            continue
        identifier = str(row.get("edit_id") or "")
        rows.append(
            {
                "id": identifier,
                "trigger": row.get("direction_ref") or "",
                "hypothesis": str(row.get("reason") or "")[:180],
                "intervention": row.get("kind") or "weight",
                "model": row.get("model") or "",
                "baseline_revision": row.get("baseline_revision") or None,
                "evaluation_status": row.get("promotion_status") or row.get("status"),
                "resources": None,
                "evidence": row.get("paired"),
                "rejection_reason": row.get("reason") if row.get("status") == "withdrawn" else "",
                "promotion": row.get("promotion_status") or row.get("status"),
                "approval": approvals.get(identifier),
                "simulated": bool(row.get("simulated")),
            }
        )
    return {"rows": rows}


def decide_experiment(home: Path, experiment_id: str, decision: str) -> dict[str, Any]:
    if decision not in {"approve", "reject"}:
        raise ValueError("decision must be approve or reject")
    path = home / "approvals.json"
    payload = _read_json(path)
    payload[experiment_id] = decision
    home.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n")
    return {"id": experiment_id, "approval": decision}


def cancel_experiments(home: Path) -> dict[str, Any]:
    request_cancel(_cfg(home))
    return {"cancelled": True}


def adapters(home: Path) -> dict[str, Any]:
    root = home / "lora_store"
    rows = []
    if root.is_dir():
        for model_dir in sorted(root.iterdir()):
            if not model_dir.is_dir():
                continue
            identity = _read_json(model_dir / "model.json")
            pointer = _read_json(model_dir / "deployed.json")
            nested = identity.get("identity") if isinstance(identity.get("identity"), dict) else {}
            rows.append(
                {
                    "model": identity.get("model") or model_dir.name,
                    "revision": nested.get("revision") or None,
                    "lineage": pointer.get("artifact_id") or None,
                    "rank": None,
                    "evidence": None,
                    "deployment": "deployed" if pointer.get("artifact_id") else "unavailable",
                    "compatibility": nested.get("architecture") or None,
                    "parent_revision": None,
                    "rollback_available": bool(pointer.get("artifact_id")),
                    "simulated": str(identity.get("model") or "").startswith("simulation:"),
                }
            )
    return {"rows": rows[:PAGE_MAX]}


def rollback_adapter(home: Path, model: str) -> dict[str, Any]:
    from ..rewriter.adapter_io import model_dirname

    directory = home / "lora_store" / model_dirname(model)
    if not directory.is_dir():
        raise ValueError("adapter directory is not present")
    previous = rollback_deployed(directory)
    return {"model": model, "restored": previous}


def history(home: Path) -> dict[str, Any]:
    state = _state(home)
    diagnoses = [row for row in state.get("diagnoses") or [] if isinstance(row, dict)]
    accuracies = [row.get("accuracy") for row in diagnoses if isinstance(row.get("accuracy"), (int, float))]
    edits = [row for row in state.get("edits") or [] if isinstance(row, dict)]
    decided = [row for row in edits if row.get("status") in {"accepted", "withdrawn"}]
    acceptance = None
    if decided:
        acceptance = sum(1 for row in decided if row.get("status") == "accepted") / len(decided)
    ranks = [row.get("rank") for row in edits if isinstance(row.get("rank"), int)]
    return {
        "targeted_accuracy": accuracies[-1] if accuracies else None,
        "capability_retention": None,
        "acceptance_rate": acceptance,
        "learning_compute": None,
        "adapter_rank": ranks[-1] if ranks else None,
        "regression_frequency": None,
        "rollback_frequency": None,
        "improvement": accuracies if len(accuracies) > 1 else None,
    }


def resources(home: Path) -> dict[str, Any]:
    cfg = _cfg(home)
    recorded = _read_json(home / "resources.json")
    profile = recorded.get("profile") or "cpu"
    try:
        plan = resource_plan(str(profile))
    except ValueError:
        plan = resource_plan("cpu")
        profile = "cpu"
    return {
        "learning_window": recorded.get("learning_window"),
        "idle_minutes": recorded.get("idle_minutes") or 15,
        "max_model_calls": recorded.get("max_model_calls"),
        "token_budget": recorded.get("token_budget"),
        "cpu": plan["memory"] == "cpu",
        "gpu_assignment": plan["experiments"],
        "gpu_memory": recorded.get("gpu_memory"),
        "concurrent_experiments": recorded.get("concurrent_experiments") or 1,
        "max_runtime_s": recorded.get("max_runtime_s"),
        "storage_quota": min(int(recorded.get("storage_quota") or cfg.memory_quota_bytes), cfg.memory_quota_bytes),
        "profile": profile,
        "allow_memory": cfg.allow_memory,
        "allow_model_modification": cfg.allow_model_modification,
        "allow_promotion": cfg.allow_promotion,
    }


def update_resources(home: Path, payload: dict) -> dict[str, Any]:
    cfg = _cfg(home)
    current = resources(home)
    allowed = (
        "learning_window",
        "idle_minutes",
        "max_model_calls",
        "token_budget",
        "gpu_memory",
        "concurrent_experiments",
        "max_runtime_s",
        "storage_quota",
        "profile",
    )
    recorded = {key: payload[key] for key in allowed if key in payload}
    if "storage_quota" in recorded:
        recorded["storage_quota"] = min(int(recorded["storage_quota"]), cfg.memory_quota_bytes)
    if "profile" in recorded and recorded["profile"] not in {"cpu", "single_gpu", "dual_gpu"}:
        raise ValueError("unknown resource profile")
    if recorded.get("concurrent_experiments", 1) > 2:
        recorded["concurrent_experiments"] = 2
    home.mkdir(parents=True, exist_ok=True)
    (home / "resources.json").write_text(json.dumps(recorded, indent=2) + "\n")
    updated = resources(home)
    updated["unchanged_authorization"] = {
        "allow_memory": current["allow_memory"],
        "allow_model_modification": current["allow_model_modification"],
    }
    return updated


def mark_private(home: Path, session_id: str) -> dict[str, Any]:
    path = home / "private_sessions.json"
    payload = _read_json(path)
    ids = payload.get("ids") if isinstance(payload.get("ids"), list) else []
    if session_id and session_id not in ids:
        ids.append(session_id)
    path.write_text(json.dumps({"ids": ids[-200:]}, indent=2) + "\n")
    return {"id": session_id, "private": True}


def _public_memory(row: dict) -> dict[str, Any]:
    return {
        "id": row.get("memory_id"),
        "memory_class": row.get("memory_class"),
        "content": str(row.get("content") or "")[:400],
        "provenance": row.get("provenance"),
        "confidence": row.get("confidence"),
        "project_id": row.get("project_id"),
        "model_scope": row.get("model_scope") or "model-independent",
        "retention": "expired" if row.get("expires_at") else "kept",
        "redacted": bool(row.get("redacted")),
        "trust": "untrusted",
    }


def _last_summary(state: dict) -> str | None:
    diagnoses = state.get("diagnoses") or []
    if not diagnoses or not isinstance(diagnoses[-1], dict):
        return None
    text = diagnoses[-1].get("summary")
    return str(text) if text else None


def _deployed(home: Path) -> str | None:
    root = home / "lora_store"
    if not root.is_dir():
        return None
    for model_dir in root.iterdir():
        pointer = _read_json(model_dir / "deployed.json")
        if pointer.get("artifact_id"):
            return str(pointer["artifact_id"])
    return None


def _profile() -> str:
    import os

    profile = os.environ.get("JOROBOT_RESOURCE_PROFILE", "cpu").strip() or "cpu"
    return profile if profile in {"cpu", "single_gpu", "dual_gpu"} else "cpu"
