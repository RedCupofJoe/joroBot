"""Production paired assessment.

The experimental two-standard-error flag stays on ``PairedResult.significant``.
This module does not treat that flag as acceptance. A zero standard error is
inconclusive. Multiplicity widens the interval. A non-inferiority margin is
separate from an improvement claim.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .paired import PairedResult, paired_test

# Two-sided 95% Student t critical values, df -> t. df above 30 uses 1.96.
_T_95 = {
    1: 12.706,
    2: 4.303,
    3: 3.182,
    4: 2.776,
    5: 2.571,
    6: 2.447,
    7: 2.365,
    8: 2.306,
    9: 2.262,
    10: 2.228,
    15: 2.131,
    20: 2.086,
    30: 2.042,
}
_Z_ALPHA = 1.959964
_Z_BETA = 0.841621


@dataclass
class Assessment:
    outcome: str
    delta: float
    se: float
    ci_low: float
    ci_high: float
    min_effect: float
    adjusted_alpha: float
    required_m: int | None
    task_deltas: list[float]
    zero_variance: bool
    seeds_reproducible: bool
    limitation: str
    attempt: int

    def as_dict(self) -> dict:
        return {
            "outcome": self.outcome,
            "delta": round(self.delta, 4),
            "se": round(self.se, 4),
            "ci_low": round(self.ci_low, 4),
            "ci_high": round(self.ci_high, 4),
            "min_effect": self.min_effect,
            "adjusted_alpha": self.adjusted_alpha,
            "required_m": self.required_m,
            "task_deltas": [round(item, 4) for item in self.task_deltas],
            "zero_variance": self.zero_variance,
            "seeds_reproducible": self.seeds_reproducible,
            "limitation": self.limitation,
            "attempt": self.attempt,
        }


def task_deltas(grades_base: list[list[int]], grades_edit: list[list[int]]) -> list[float]:
    result = paired_test(grades_base, grades_edit)
    deltas = []
    for base_row, edit_row in zip(grades_base, grades_edit):
        n = len(base_row)
        deltas.append(sum(edit - base for base, edit in zip(base_row, edit_row)) / n)
    # Touch result so a mismatched shape still raises from paired_test.
    if result.m != len(deltas):
        raise ValueError("task delta count does not match the paired test")
    return deltas


def required_sample(delta: float, se: float, m: int, *, power: float = 0.8) -> int | None:
    """Paired-sample size for the observed effect. ``power`` selects 80% only."""

    if power != 0.8 or delta <= 0 or se <= 0 or m < 2:
        return None
    sd = se * math.sqrt(m)
    needed = math.ceil(((_Z_ALPHA + _Z_BETA) ** 2) * (sd**2) / (delta**2))
    return max(int(needed), 2)


def _critical(df: int, comparisons: int) -> float:
    """Bonferroni widening: more comparisons use a larger critical value.

    Without SciPy the table is the 95% row. Each extra comparison steps one
    row toward a smaller df, which is conservative.
    """

    if comparisons < 1:
        raise ValueError("comparisons must be positive")
    target = max(1, df - (comparisons - 1))
    choices = [item for item in _T_95 if item <= target]
    return _T_95[max(choices)] if choices else _T_95[1]


def assess(
    result: PairedResult,
    differences: list[float] | None = None,
    *,
    min_effect: float = 0.05,
    alpha: float = 0.05,
    comparisons: int = 1,
    noninferiority_margin: float = 0.05,
    seeds_reproducible: bool = True,
    attempt: int = 1,
    max_attempts: int = 3,
) -> Assessment:
    """Classify one paired result. Zero variance is never an improvement."""

    limitation = ""
    if not seeds_reproducible:
        limitation = "external API generations are not seed-reproducible"
    if attempt > max_attempts:
        return _make(
            "inconclusive",
            result,
            differences or [],
            min_effect,
            alpha / comparisons,
            None,
            seeds_reproducible,
            "repeated testing without new evidence",
            attempt,
            0.0,
            0.0,
        )
    if result.m < 2 or result.se == 0:
        return _make(
            "inconclusive",
            result,
            differences or [],
            min_effect,
            alpha / comparisons,
            None,
            seeds_reproducible,
            limitation or "zero variance is not acceptance",
            attempt,
            result.delta,
            result.delta,
        )
    critical = _critical(result.m - 1, comparisons)
    half = critical * result.se
    low = result.delta - half
    high = result.delta + half
    needed = required_sample(result.delta, result.se, result.m)
    if low >= min_effect and result.delta > 0:
        outcome = "improved"
    elif high <= -noninferiority_margin:
        outcome = "inferior"
    elif low >= -noninferiority_margin:
        outcome = "non_inferior"
    else:
        outcome = "inconclusive"
    return _make(
        outcome,
        result,
        differences or [],
        min_effect,
        alpha / comparisons,
        needed,
        seeds_reproducible,
        limitation,
        attempt,
        low,
        high,
    )


def _make(
    outcome: str,
    result: PairedResult,
    differences: list[float],
    min_effect: float,
    adjusted_alpha: float,
    required_m: int | None,
    seeds_reproducible: bool,
    limitation: str,
    attempt: int,
    low: float,
    high: float,
) -> Assessment:
    return Assessment(
        outcome=outcome,
        delta=result.delta,
        se=result.se,
        ci_low=low,
        ci_high=high,
        min_effect=min_effect,
        adjusted_alpha=adjusted_alpha,
        required_m=required_m,
        task_deltas=list(differences),
        zero_variance=result.se == 0 and result.m > 1,
        seeds_reproducible=seeds_reproducible,
        limitation=limitation,
        attempt=attempt,
    )
