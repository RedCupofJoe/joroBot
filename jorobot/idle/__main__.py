"""Run one scheduled sleep cycle. ``python -m jorobot.idle.cycle`` is not used.

The module path is ``python -m jorobot.idle``.
"""

from __future__ import annotations

import os

from ..config import JoroConfig
from .cycle import scheduled_cycle


def main() -> int:
    cfg = JoroConfig()
    profile = os.environ.get("JOROBOT_RESOURCE_PROFILE", "cpu").strip() or "cpu"
    dry_run = (os.environ.get("JOROBOT_MODEL", "fake").strip() or "fake") == "fake"
    result = scheduled_cycle(cfg, dry_run=dry_run, profile=profile)
    if result is None:
        print("[cycle] idle gate skipped")
        return 0
    print(f"[cycle] {result.get('status')}")
    return 0 if result.get("status") in {None, "complete", "deferred", "cancelled", "interrupted"} else 1


if __name__ == "__main__":
    raise SystemExit(main())