"""Idle detection: run self-improvement sessions between chats.

The OpenChamber plugin writes ``data/last_activity.json`` on worker
dispatches and skips the ``jorobot-idle`` agent, so a scheduled run of
``run_if_idle`` can tell a quiet harness from one that is mid-chat.
"""

from __future__ import annotations

from ..config import JoroConfig
from .heartbeat import HEARTBEAT, idle_seconds, record_activity  # noqa: F401


def run_if_idle(
    cfg: JoroConfig, *, idle_minutes: float = 15.0, dry_run: bool = False
) -> dict | None:
    """Run one sleep cycle when the harness is quiet and no request is active."""
    from .cycle import scheduled_cycle

    result = scheduled_cycle(cfg, idle_minutes=idle_minutes, dry_run=dry_run)
    if not isinstance(result, dict) or result.get("status") != "complete":
        return None
    return result.get("session")
