"""Deploy a versioned adapter without rewriting the base checkpoint.

Success requires a compatible identity and a production model id that
matches the adapter. OpenCode's selected model is not assumed. A failure
after the promotion starts restores the previous pointer.
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path

from .registry import (
    ModelIdentity,
    assert_compatible,
    begin_promotion,
    commit_promotion,
    read_journal,
    read_pointer,
    recover_promotion,
    write_identity,
    write_pointer,
)


def seal_checkpoint(path: Path, payload: bytes) -> None:
    """Write a checkpoint once. A second write is refused."""

    if path.exists():
        raise ValueError(f"checkpoint {path} is immutable")
    path.write_bytes(payload)


def vllm_available() -> bool:
    try:
        importlib.import_module("vllm")
    except ImportError:
        return False
    return True


def deploy_adapter(
    directory: Path,
    *,
    artifact_id: str,
    adapter: ModelIdentity,
    target: ModelIdentity,
    production_model: str,
    category: str,
    parts: list[str],
    composition_tested: bool,
) -> str:
    """Point deployment at ``artifact_id`` or roll back if verification fails."""

    if category not in {"rank1", "activation", "steering"}:
        raise ValueError(f"unknown adapter category {category}")
    if len(parts) > 1 and not composition_tested:
        raise ValueError("adapter composition has not been tested")
    assert_compatible(adapter, target)
    previous = read_pointer(directory)
    begin_promotion(directory, artifact_id, previous)
    try:
        if production_model != target.model_id:
            raise ValueError(
                f"production model {production_model} is not {target.model_id}"
            )
        write_identity(directory, target)
        commit_promotion(directory, artifact_id)
    except Exception:
        recover_promotion(directory)
        raise
    return artifact_id


def rollback_deployed(directory: Path) -> str | None:
    """Restore the pointer recorded before the current deployment."""

    current = read_pointer(directory)
    if not current:
        raise ValueError("no deployed adapter to roll back")
    previous = None
    for event in reversed(read_journal(directory)):
        if event.get("step") == "started" and event.get("artifact_id") == current:
            previous = event.get("previous") or None
            break
    write_pointer(directory, previous)
    journal = directory / "promotion.jsonl"
    with journal.open("a") as handle:
        handle.write(json.dumps({"step": "rolled_back", "artifact_id": previous}) + "\n")
    return previous
