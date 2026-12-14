"""Logical install profiles for one application.

CORE is the Python package. PLUGIN and STANDALONE add the files already in
this repository. LOCAL and RESEARCH are optional extras. None of these is a
separate product.
"""

from __future__ import annotations

PROFILES = {
    "core": {
        "extras": ["ledger"],
        "components": ["jorobot"],
    },
    "plugin": {
        "extras": ["ledger"],
        "components": ["jorobot", "openchamber/plugin"],
    },
    "standalone": {
        "extras": ["ledger"],
        "components": ["jorobot", "ui"],
    },
    "local": {
        "extras": ["ledger", "local"],
        "components": ["jorobot"],
    },
    "research": {
        "extras": ["ledger", "research"],
        "components": ["jorobot"],
    },
}


def profile_extras(name: str) -> list[str]:
    key = name.strip().lower()
    if key not in PROFILES:
        raise KeyError(key)
    return list(PROFILES[key]["extras"])
