"""Matched activation summaries.

Trajectories are reduced to per-layer means and last-token vectors while
they are read. The full token tensor is not returned. A direction fitted on
one split is only a correlation until a later hook test marks it causal.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .vectors import ContrastDirection


@dataclass
class LayerSummary:
    layer: int
    tokens: int
    mean: np.ndarray
    last: np.ndarray


@dataclass
class TrajectorySummary:
    seed: int
    outcome: str
    layers: list[LayerSummary] = field(default_factory=list)


def summarize_trajectory(seed: int, outcome: str, layers: list[np.ndarray]) -> TrajectorySummary:
    """Reduce each layer immediately. ``layers`` entries are ``(seq, d)``."""

    reduced: list[LayerSummary] = []
    for index, hidden in enumerate(layers):
        array = np.asarray(hidden, dtype=np.float64)
        if array.ndim != 2 or array.shape[0] == 0:
            raise ValueError(f"layer {index} must be a non-empty token matrix")
        reduced.append(
            LayerSummary(
                layer=index,
                tokens=int(array.shape[0]),
                mean=array.mean(axis=0),
                last=array[-1].copy(),
            )
        )
    return TrajectorySummary(seed=seed, outcome=outcome, layers=reduced)


def normalize_summary(summary: TrajectorySummary) -> TrajectorySummary:
    """Scale each layer mean and last token to unit variance."""

    layers = []
    for layer in summary.layers:
        layers.append(
            LayerSummary(
                layer=layer.layer,
                tokens=layer.tokens,
                mean=_unit_variance(layer.mean),
                last=_unit_variance(layer.last),
            )
        )
    return TrajectorySummary(seed=summary.seed, outcome=summary.outcome, layers=layers)


def contrast_direction(
    failing: list[TrajectorySummary],
    passing: list[TrajectorySummary],
    *,
    label_fail: str = "fail",
    label_ok: str = "ok",
) -> ContrastDirection | None:
    """Mean-difference on normalized layer means. Evidence kind is correlation."""

    if not failing or not passing:
        return None
    n_layers = len(failing[0].layers)
    best: ContrastDirection | None = None
    for layer in range(n_layers):
        fail_stack = np.stack([item.layers[layer].mean for item in failing])
        ok_stack = np.stack([item.layers[layer].mean for item in passing])
        pooled = np.concatenate([fail_stack, ok_stack], axis=0)
        scale = np.maximum(pooled.std(axis=0), 1e-9)
        diff = (fail_stack.mean(axis=0) - ok_stack.mean(axis=0)) / scale
        norm = float(np.linalg.norm(diff))
        if norm < 1e-9:
            continue
        if best is None or norm > best.separation:
            best = ContrastDirection(
                layer=layer,
                vector=diff / norm,
                separation=norm,
                label_fail=label_fail,
                label_ok=label_ok,
                provenance={
                    "seeds": sorted({item.seed for item in failing + passing}),
                    "n_fail": len(failing),
                    "n_ok": len(passing),
                    "evidence": "correlation",
                    "positions": ["mean", "last"],
                },
            )
    return best


def held_out_alignment(
    direction: ContrastDirection,
    failing: list[TrajectorySummary],
    passing: list[TrajectorySummary],
) -> float:
    """Cosine between the fitted direction and a held-out mean difference."""

    check = contrast_direction(failing, passing)
    if check is None or check.layer != direction.layer:
        return 0.0
    return float(np.dot(direction.vector, check.vector))


def mark_evidence(direction: ContrastDirection, *, improved: bool, regressed: bool) -> str:
    """A hook test that helps the target and does not regress is causal evidence."""

    kind = "causal" if improved and not regressed else "correlation"
    direction.provenance = {**direction.provenance, "evidence": kind}
    return kind


def _unit_variance(vector: np.ndarray) -> np.ndarray:
    centered = vector - float(vector.mean())
    scale = float(np.std(centered))
    if scale < 1e-9:
        return centered
    return centered / scale
