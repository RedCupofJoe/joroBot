"""The configuration that was actually scored.

Baseline and candidate each freeze model revision, adapters, steering,
inference parameters, retrieval, tool permissions, and workflow. Promotion
compares that frozen document to the artifact about to be deployed.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any


def freeze_configuration(
    *,
    model_revision: str,
    adapters: list[str] | None = None,
    steering: list[str] | None = None,
    inference: dict[str, Any] | None = None,
    retrieval: dict[str, Any] | None = None,
    tool_permissions: dict[str, Any] | None = None,
    workflow: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "model_revision": model_revision,
        "adapters": list(adapters or []),
        "steering": list(steering or []),
        "inference": dict(inference or {}),
        "retrieval": dict(retrieval or {}),
        "tool_permissions": dict(tool_permissions or {}),
        "workflow": dict(workflow or {}),
    }


def digest(payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()[:16]


def artifact_document(kind: str, body: dict[str, Any]) -> dict[str, Any]:
    return {"kind": kind, "body": body}


def same_artifact(tested_digest: str, deployed: dict[str, Any]) -> bool:
    return tested_digest == digest(deployed)
