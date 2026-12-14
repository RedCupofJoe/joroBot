"""Rank-1 factors and low-rank consolidation without a dense delta.

For a unit direction ``u`` and strength ``alpha``:

    B = -alpha * u
    A = u^T W
    dW = B @ A

That is the same matrix as ``rank1_delta``. Merging adapters concatenates
the factors, takes a reduced QR, and runs ``svd_compress`` on the small
matrix. ``svd_compress`` still refuses a rank above ``rank_max``.
"""

from __future__ import annotations

import numpy as np

from .delta import svd_compress


def rank1_factors(W: np.ndarray, u: np.ndarray, alpha: float) -> tuple[np.ndarray, np.ndarray]:
    """Return ``(A, B)`` with ``A`` shaped ``(1, in)`` and ``B`` shaped ``(out, 1)``."""

    weight = np.asarray(W, dtype=np.float64)
    direction = np.asarray(u, dtype=np.float64).reshape(-1)
    if weight.ndim != 2:
        raise ValueError("W must be a matrix")
    if direction.shape[0] != weight.shape[0]:
        raise ValueError(
            f"direction length {direction.shape[0]} != out_features {weight.shape[0]}"
        )
    if not np.isfinite(weight).all() or not np.isfinite(direction).all() or not np.isfinite(alpha):
        raise ValueError("rank-1 factors require finite values")
    norm = float(np.linalg.norm(direction))
    if norm == 0.0:
        raise ValueError("direction norm is zero")
    unit = direction / norm
    row = unit @ weight
    factor_a = row.reshape(1, -1)
    factor_b = (-float(alpha) * unit).reshape(-1, 1)
    return factor_a, factor_b


def consolidate_factors(
    pairs: list[tuple[np.ndarray, np.ndarray]],
    *,
    tol: float = 1e-3,
    rank_max: int = 16,
) -> tuple[int, np.ndarray, np.ndarray, float]:
    """Compress concatenated ``(A, B)`` pairs. Returns ``(rank, B, A, explained)``."""

    if not pairs:
        raise ValueError("no factors to consolidate")
    factor_as = [np.asarray(factor_a, dtype=np.float64) for factor_a, _factor_b in pairs]
    factor_bs = [np.asarray(factor_b, dtype=np.float64) for _factor_a, factor_b in pairs]
    out_features = factor_bs[0].shape[0]
    in_features = factor_as[0].shape[1]
    for factor_a, factor_b in zip(factor_as, factor_bs):
        if factor_a.ndim != 2 or factor_b.ndim != 2:
            raise ValueError("factors must be matrices")
        if factor_a.shape[0] != factor_b.shape[1]:
            raise ValueError("A rows must match B columns")
        if factor_b.shape[0] != out_features or factor_a.shape[1] != in_features:
            raise ValueError("factor shapes do not match")
        if not np.isfinite(factor_a).all() or not np.isfinite(factor_b).all():
            raise ValueError("factors must be finite")
    stacked_a = np.concatenate(factor_as, axis=0)
    stacked_b = np.concatenate(factor_bs, axis=1)
    q_factor, r_factor = np.linalg.qr(stacked_b, mode="reduced")
    small = r_factor @ stacked_a
    rank, small_b, small_a, explained = svd_compress(small, tol=tol, rank_max=rank_max)
    if rank == 0:
        return 0, np.zeros((out_features, 0)), np.zeros((0, in_features)), explained
    return rank, q_factor @ small_b, small_a, explained


def dense_reference(pairs: list[tuple[np.ndarray, np.ndarray]]) -> np.ndarray:
    """Sum ``B @ A`` the way the previous merger did, for a numerical check."""

    total = None
    for factor_a, factor_b in pairs:
        delta = np.asarray(factor_b, dtype=np.float64) @ np.asarray(factor_a, dtype=np.float64)
        total = delta if total is None else total + delta
    if total is None:
        raise ValueError("no factors to consolidate")
    return total


def intermediate_bytes(out_features: int, in_features: int, rank: int) -> dict[str, int]:
    """Bytes touched by the dense SVD path and by the factor path."""

    item = 8
    return {
        "dense": out_features * in_features * item,
        "factors": (out_features * rank + rank * in_features + rank * rank) * item,
    }
