"""Active user requests, counted explicitly.

The heartbeat timestamp is not the only signal. A request stays active
until ``end_request`` removes it. The sleep cycle does not start while
the count is above zero.
"""

from __future__ import annotations

import json
import time

from ..config import JoroConfig

REQUESTS = "active_requests.json"


def _path(cfg: JoroConfig):
    return cfg.home / REQUESTS


def _load(cfg: JoroConfig) -> dict:
    path = _path(cfg)
    if not path.is_file():
        return {"requests": {}}
    try:
        payload = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return {"requests": {}}
    if not isinstance(payload, dict) or not isinstance(payload.get("requests"), dict):
        return {"requests": {}}
    return payload


def _save(cfg: JoroConfig, payload: dict) -> None:
    cfg.ensure_dirs()
    _path(cfg).write_text(json.dumps(payload, indent=2) + "\n")


def begin_request(cfg: JoroConfig, request_id: str) -> None:
    payload = _load(cfg)
    payload["requests"][request_id] = {"state": "active", "started": time.time()}
    _save(cfg, payload)


def end_request(cfg: JoroConfig, request_id: str) -> None:
    payload = _load(cfg)
    payload["requests"].pop(request_id, None)
    _save(cfg, payload)


def active_request_count(cfg: JoroConfig) -> int:
    payload = _load(cfg)
    return sum(1 for row in payload["requests"].values() if row.get("state") == "active")
