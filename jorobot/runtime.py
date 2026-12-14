"""One runtime contract for the Python engine and the OpenCode plugin.

``ledger_home`` is the data-directory rule. The plugin implements the same
steps in ``openchamber/plugin/index.js``. Environment variables win, then
the installation record, then the project directory. A standalone install
keeps its own ``data/`` directory. Any other project gets ``.jorobot/`` so
two projects do not share a ledger.

``JOROBOT_HOME`` replaces that choice. A simulation session appends
``simulation`` and does not write the production directory.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1


def _same(left: str, right: str) -> bool:
    if not left or not right:
        return False
    try:
        return Path(left).resolve() == Path(right).resolve()
    except OSError:
        return left == right


def ledger_home(
    project: str,
    install: dict[str, Any] | None,
    env: dict[str, str] | None = None,
) -> str:
    """Directory for transcripts, the ledger, and the runtime manifest."""

    environ = os.environ if env is None else env
    override = (environ.get("JOROBOT_HOME") or "").strip()
    if override:
        path = Path(override)
        if path.is_absolute():
            return str(path)
        return str(Path(project) / path)
    if not install or not install.get("root"):
        return str(Path(project) / "data")
    root = str(install["root"])
    mode = install.get("mode")
    if mode == "standalone" and _same(project, root):
        return str(Path(root) / "data")
    if mode == "standalone":
        return str(Path(project) / ".jorobot")
    if mode == "plugin" and _same(project, root):
        return str(Path(root) / "data")
    if mode == "plugin":
        return str(Path(project) / ".jorobot")
    return str(Path(project) / "data")


def project_id(project: str) -> str:
    return hashlib.sha256(project.encode()).hexdigest()[:16]


def installation_id(install: dict[str, Any] | None) -> str:
    if install and install.get("installation_id"):
        return str(install["installation_id"])
    root = str((install or {}).get("root") or "uninstalled")
    return hashlib.sha256(root.encode()).hexdigest()[:16]


def policy_profile(flags: dict[str, bool]) -> str:
    if not any(flags.values()):
        return "closed"
    enabled = sorted(name for name, value in flags.items() if value)
    return "custom:" + ",".join(enabled)


def resolve_manifest(
    project: str,
    install: dict[str, Any] | None,
    *,
    env: dict[str, str] | None = None,
    simulation: bool = False,
    model: str = "",
    interpreter: str = "",
) -> dict[str, Any]:
    """The versioned document both runtimes persist under the data directory."""

    environ = os.environ if env is None else env
    data = ledger_home(project, install, environ)
    if simulation:
        data = str(Path(data) / "simulation")
    chosen_model = model or (environ.get("JOROBOT_MODEL") or "").strip() or "fake"
    flags = {
        "transcripts": (environ.get("JOROBOT_ALLOW_TRANSCRIPTS") or "").strip() in {"1", "true", "yes"},
        "memory": (environ.get("JOROBOT_ALLOW_MEMORY") or "").strip() in {"1", "true", "yes"},
        "api_eval": (environ.get("JOROBOT_ALLOW_API_EVAL") or "").strip() in {"1", "true", "yes"},
        "model_modification": (environ.get("JOROBOT_ALLOW_MODEL_MODIFICATION") or "").strip()
        in {"1", "true", "yes"},
        "promotion": (environ.get("JOROBOT_ALLOW_PROMOTION") or "").strip() in {"1", "true", "yes"},
        "synthetic": (environ.get("JOROBOT_ALLOW_SYNTHETIC") or "").strip() in {"1", "true", "yes"},
        "background": (environ.get("JOROBOT_ALLOW_BACKGROUND") or "").strip() in {"1", "true", "yes"},
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "installation_id": installation_id(install),
        "deployment_mode": str((install or {}).get("mode") or "unknown"),
        "installation_root": str((install or {}).get("root") or ""),
        "project_root": project,
        "project_id": project_id(project),
        "data_directory": data,
        "runtime_interpreter": interpreter or str((install or {}).get("python") or ""),
        "learning_environment": "simulation" if simulation else "production",
        "model_identity": chosen_model,
        "policy_profile": policy_profile(flags),
    }


def write_manifest(directory: Path, manifest: dict[str, Any]) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "runtime.json"
    path.write_text(json.dumps(manifest, indent=2) + "\n")
    return path
