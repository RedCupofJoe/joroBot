"""Bounded search for intervention strength.

The grid is fixed and deterministic. The development score chooses alpha.
A confirmation score is recorded and does not change the choice. Optuna is
optional and unused unless the caller asks and the package imports.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable


def search_alpha(
    score,
    *,
    low: float = 0.1,
    high: float = 1.0,
    steps: int = 5,
) -> list[tuple[float, float]]:
    """Score ``steps`` evenly spaced strengths, including both endpoints."""

    if steps < 2 or high < low:
        raise ValueError("strength search needs an ascending range and at least two steps")
    grid = [low + (high - low) * index / (steps - 1) for index in range(steps)]
    return [(alpha, float(score(alpha))) for alpha in grid]


def choose_alpha(
    development: Callable[[float], float],
    confirmation: Callable[[float], float],
    *,
    low: float = 0.1,
    high: float = 1.0,
    steps: int = 5,
) -> dict:
    """Pick the development winner and report its confirmation score."""

    ranked = search_alpha(development, low=low, high=high, steps=steps)
    alpha, dev_score = max(ranked, key=lambda item: item[1])
    return {
        "alpha": alpha,
        "development": dev_score,
        "confirmation": float(confirmation(alpha)),
        "grid": ranked,
    }


def optuna_available() -> bool:
    try:
        importlib.import_module("optuna")
    except ImportError:
        return False
    return True
