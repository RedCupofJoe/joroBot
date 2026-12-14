"""Deterministic sleep cycle.

Stages run in a fixed order. A lease file stops a second cycle from
starting. A dead owner's checkpoint is resumed. CPU work never asks for
a GPU. Synthetic practice is labeled discovery and cannot confirm an
intervention.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Callable

from ..config import JoroConfig
from ..ledger.permissions import LearningDenied
from .requests import active_request_count

STAGES = (
    "WAKE",
    "LIGHT_SLEEP",
    "DEEP_SLEEP",
    "DREAMING",
    "VALIDATION",
    "CONSOLIDATION",
)

RESOURCE_PROFILES = {
    "cpu": {"memory": "cpu", "experiments": "cpu", "validation": "cpu", "cross_gpu": False},
    "single_gpu": {
        "memory": "cpu",
        "experiments": "cuda:0",
        "validation": "cuda:0",
        "cross_gpu": False,
    },
    "dual_gpu": {
        "memory": "cpu",
        "experiments": "cuda:0",
        "validation": "cuda:1",
        "cross_gpu": False,
    },
}


def resource_plan(profile: str) -> dict[str, Any]:
    if profile not in RESOURCE_PROFILES:
        raise ValueError(f"unknown resource profile {profile}")
    return dict(RESOURCE_PROFILES[profile])


def dream_examples(cfg: JoroConfig) -> list[dict[str, Any]]:
    """Synthetic practice. Empty unless synthetic generation is authorized."""

    if not cfg.allow_synthetic:
        return []
    return [
        {
            "text": "practice the same task shape with a new input",
            "provenance": {"source": "synthetic", "bank": "discovery"},
            "verified": False,
        }
    ]


def usable_as_confirmation(example: dict[str, Any]) -> bool:
    """Synthetic discovery examples are not independent confirmation."""

    provenance = example.get("provenance") or {}
    if provenance.get("source") == "synthetic":
        return False
    if provenance.get("bank") == "discovery":
        return False
    return bool(example.get("verified"))


def _run_dir(cfg: JoroConfig) -> Path:
    path = cfg.home / "run"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _lease_path(cfg: JoroConfig) -> Path:
    return _run_dir(cfg) / "cycle.lock"


def _checkpoint_path(cfg: JoroConfig) -> Path:
    return _run_dir(cfg) / "cycle.json"


def _cancel_path(cfg: JoroConfig) -> Path:
    return _run_dir(cfg) / "cycle.cancel"


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _read_checkpoint(cfg: JoroConfig) -> dict[str, Any]:
    path = _checkpoint_path(cfg)
    if not path.is_file():
        return {"completed": [], "status": "new"}
    try:
        payload = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return {"completed": [], "status": "new"}
    if not isinstance(payload, dict):
        return {"completed": [], "status": "new"}
    payload.setdefault("completed", [])
    return payload


def _write_checkpoint(cfg: JoroConfig, payload: dict[str, Any]) -> None:
    _checkpoint_path(cfg).write_text(json.dumps(payload, indent=2) + "\n")


def request_cancel(cfg: JoroConfig) -> None:
    _run_dir(cfg)
    _cancel_path(cfg).write_text("cancel\n")


def _cancelled(cfg: JoroConfig) -> bool:
    return _cancel_path(cfg).is_file()


def acquire_lease(cfg: JoroConfig) -> bool:
    """Take the cycle lease. A dead owner is cleared so the job can resume."""

    path = _lease_path(cfg)
    if path.exists():
        try:
            owner = json.loads(path.read_text())
            pid = int(owner.get("pid", 0))
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            pid = 0
        if _pid_alive(pid):
            return False
        path.unlink()
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return False
    os.write(fd, json.dumps({"pid": os.getpid(), "started": time.time()}).encode())
    os.close(fd)
    return True


def release_lease(cfg: JoroConfig) -> None:
    path = _lease_path(cfg)
    if path.exists():
        path.unlink()


def run_cycle(
    cfg: JoroConfig,
    *,
    dry_run: bool = False,
    profile: str = "cpu",
    max_runtime_s: float | None = None,
    session_runner: Callable[[JoroConfig], dict] | None = None,
    on_stage: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Run the sleep cycle once, or resume an interrupted checkpoint."""

    plan = resource_plan(profile)
    if active_request_count(cfg) > 0:
        return {"status": "deferred", "reason": "active requests", "stages": [], "resources": plan}
    if not acquire_lease(cfg):
        return {"status": "duplicate", "reason": "a cycle lease is already held", "stages": [], "resources": plan}
    started = time.time()
    checkpoint = _read_checkpoint(cfg)
    completed = [] if checkpoint.get("status") == "complete" else list(checkpoint.get("completed") or [])
    stages_run: list[str] = []
    session: dict[str, Any] | None = None
    dreams: list[dict[str, Any]] = []
    try:
        for stage in STAGES:
            if stage in completed:
                continue
            if _cancelled(cfg):
                _cancel_path(cfg).unlink(missing_ok=True)
                _write_checkpoint(cfg, {"completed": completed, "status": "cancelled"})
                return _result("cancelled", stages_run, plan, session, dreams)
            if max_runtime_s is not None and time.time() - started >= max_runtime_s:
                _write_checkpoint(cfg, {"completed": completed, "status": "interrupted"})
                return _result("interrupted", stages_run, plan, session, dreams)
            if stage == "DEEP_SLEEP":
                session = _deep_sleep(cfg, dry_run=dry_run, profile=profile, session_runner=session_runner)
            elif stage == "DREAMING":
                dreams = dream_examples(cfg)
            elif stage == "VALIDATION":
                dreams = [item for item in dreams if usable_as_confirmation(item)]
            completed.append(stage)
            stages_run.append(stage)
            _write_checkpoint(cfg, {"completed": completed, "status": "running"})
            if on_stage is not None:
                on_stage(stage)
        if _cancel_path(cfg).exists():
            _cancel_path(cfg).unlink()
        _write_checkpoint(cfg, {"completed": completed, "status": "complete"})
        return _result("complete", stages_run, plan, session, dreams)
    finally:
        release_lease(cfg)


def _deep_sleep(
    cfg: JoroConfig,
    *,
    dry_run: bool,
    profile: str,
    session_runner: Callable[[JoroConfig], dict] | None,
) -> dict[str, Any]:
    """Model experiments. CPU profiles stay on the CPU device."""

    if session_runner is not None:
        return session_runner(cfg)
    if profile == "cpu" and not dry_run and not cfg.simulation and cfg.model.startswith("local:"):
        return {"skipped": "cpu profile does not run a local weight experiment"}
    from .session import run_idle_session

    return run_idle_session(cfg, dry_run=dry_run)


def _result(
    status: str,
    stages: list[str],
    plan: dict[str, Any],
    session: dict[str, Any] | None,
    dreams: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "status": status,
        "stages": stages,
        "resources": plan,
        "session": session,
        "dreams": dreams,
    }


def scheduled_cycle(
    cfg: JoroConfig,
    *,
    idle_minutes: float = 15.0,
    dry_run: bool = False,
    profile: str = "cpu",
) -> dict[str, Any] | None:
    """The scheduler entry. An agent does not invent this command."""

    if not cfg.allow_background:
        raise LearningDenied("background experimentation is not authorized")
    from .heartbeat import idle_seconds

    if active_request_count(cfg) > 0:
        return {"status": "deferred", "reason": "active requests", "stages": []}
    elapsed = idle_seconds(cfg)
    if elapsed is not None and elapsed < idle_minutes * 60:
        return None
    return run_cycle(cfg, dry_run=dry_run, profile=profile)
