"""Model identity and the promotion journal for adapter deployment.

Compatibility uses the checkpoint revision plus tokenizer, architecture,
chat template, and quantization. A display name is not enough. The
deployment pointer is ``deployed.json``, replaced atomically. A journal
entry of ``started`` without ``committed`` is rolled back to the previous
pointer by ``recover_promotion``.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class ModelIdentity:
    model_id: str
    revision: str = ""
    checkpoint_fingerprint: str = ""
    tokenizer: str = ""
    architecture: str = ""
    chat_template: str = ""
    quantization: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


def identity_from_mapping(payload: dict | None, model_id: str = "") -> ModelIdentity:
    data = payload or {}
    return ModelIdentity(
        model_id=str(data.get("model_id") or model_id or ""),
        revision=str(data.get("revision") or ""),
        checkpoint_fingerprint=str(data.get("checkpoint_fingerprint") or ""),
        tokenizer=str(data.get("tokenizer") or ""),
        architecture=str(data.get("architecture") or ""),
        chat_template=str(data.get("chat_template") or ""),
        quantization=str(data.get("quantization") or ""),
    )


def compatible(artifact: ModelIdentity, target: ModelIdentity) -> bool:
    """True only when the immutable fields match.

    Empty revisions do not match, including when the display names are equal.
    """

    if not artifact.revision or not target.revision:
        return False
    return (
        artifact.revision == target.revision
        and artifact.checkpoint_fingerprint == target.checkpoint_fingerprint
        and artifact.tokenizer == target.tokenizer
        and artifact.architecture == target.architecture
        and artifact.chat_template == target.chat_template
        and artifact.quantization == target.quantization
    )


def assert_compatible(artifact: ModelIdentity, target: ModelIdentity) -> None:
    if not compatible(artifact, target):
        raise ValueError(
            "adapter is not compatible with this checkpoint revision"
        )


def read_identity(directory: Path, model_id: str = "") -> ModelIdentity:
    path = directory / "model.json"
    if not path.is_file():
        return ModelIdentity(model_id=model_id)
    try:
        payload = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return ModelIdentity(model_id=model_id)
    if not isinstance(payload, dict):
        return ModelIdentity(model_id=model_id)
    nested = payload.get("identity") if isinstance(payload.get("identity"), dict) else payload
    return identity_from_mapping(nested, model_id or str(payload.get("model") or ""))


def write_identity(directory: Path, identity: ModelIdentity) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "model.json"
    existing: dict = {}
    if path.is_file():
        try:
            loaded = json.loads(path.read_text())
            if isinstance(loaded, dict):
                existing = loaded
        except (OSError, json.JSONDecodeError):
            existing = {}
    existing["model"] = identity.model_id
    existing["identity"] = identity.as_dict()
    path.write_text(json.dumps(existing, indent=2) + "\n")
    return path


def _journal(directory: Path) -> Path:
    return directory / "promotion.jsonl"


def _append(directory: Path, entry: dict) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    with _journal(directory).open("a") as handle:
        handle.write(json.dumps(entry) + "\n")


def read_journal(directory: Path) -> list[dict]:
    path = _journal(directory)
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        rows.append(json.loads(line))
    return rows


def read_pointer(directory: Path) -> str | None:
    path = directory / "deployed.json"
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    artifact = payload.get("artifact_id")
    return str(artifact) if artifact else None


def write_pointer(directory: Path, artifact_id: str | None) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "deployed.json"
    if not artifact_id:
        if path.exists():
            path.unlink()
        return
    tmp = directory / "deployed.json.tmp"
    tmp.write_text(json.dumps({"artifact_id": artifact_id}) + "\n")
    os.replace(tmp, path)


def begin_promotion(directory: Path, artifact_id: str, previous: str | None) -> None:
    _append(
        directory,
        {"step": "started", "artifact_id": artifact_id, "previous": previous},
    )


def commit_promotion(directory: Path, artifact_id: str) -> None:
    write_pointer(directory, artifact_id)
    _append(directory, {"step": "committed", "artifact_id": artifact_id})


def recover_promotion(directory: Path) -> str | None:
    """Restore the previous pointer when a promotion stopped before commit."""

    events = read_journal(directory)
    if not events:
        return read_pointer(directory)
    last = events[-1]
    if last.get("step") != "started":
        return read_pointer(directory)
    previous = last.get("previous") or None
    write_pointer(directory, previous)
    _append(directory, {"step": "recovered", "artifact_id": previous})
    return previous
