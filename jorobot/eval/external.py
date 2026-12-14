"""Optional evaluation integrations.

EvalPlus, HumanEval, Hypothesis, and SciPy are not required. Missing
packages are reported as unavailable. Nothing here downloads them.
"""

from __future__ import annotations

import importlib


def _present(name: str) -> bool:
    try:
        importlib.import_module(name)
    except ImportError:
        return False
    return True


def optional_status() -> dict[str, bool]:
    return {
        "evalplus": _present("evalplus"),
        "humaneval": _present("human_eval"),
        "hypothesis": _present("hypothesis"),
        "scipy": _present("scipy"),
    }


def load_optional_bank(name: str) -> dict:
    """Return a bank only when its package is installed."""

    module = {"evalplus": "evalplus", "humaneval": "human_eval", "property": "hypothesis"}.get(name)
    if module is None or not _present(module):
        return {"name": name, "available": False, "tasks": []}
    imported = importlib.import_module(module)
    return {"name": name, "available": True, "module": imported.__name__, "tasks": []}
