"""Learning actions that stay off until an operator turns them on.

The flags live on ``JoroConfig`` and are read from the environment when
the config is built. Model output cannot set them. A dry-run or a fake
model writes the simulation ledger only; those records are not a
production promotion.
"""

from __future__ import annotations

from ..config import JoroConfig


class LearningDenied(PermissionError):
    """An idle action was requested without its configuration flag."""


def is_simulation(cfg: JoroConfig) -> bool:
    if cfg.simulation:
        return True
    model = cfg.model or ""
    return model == "fake" or model.startswith("simulation:")


def record_model(cfg: JoroConfig) -> str:
    """Identity stored on ledger rows.

    Simulation rows never keep a real model id, so a dry-run cannot land
    in the steering set of a model that serves chats.
    """

    if is_simulation(cfg):
        return "simulation:fake"
    return cfg.model


def is_simulated_record(row: dict) -> bool:
    if row.get("simulated") is True:
        return True
    model = str(row.get("model") or "")
    return model == "fake" or model.startswith("simulation:")


def assert_production_promotion(cfg: JoroConfig, row: dict) -> None:
    """Refuse simulation evidence and unauthorized activation."""

    if is_simulation(cfg) or is_simulated_record(row):
        raise LearningDenied("simulation evidence cannot be promoted")
    if not cfg.allow_promotion:
        raise LearningDenied("automatic promotion is not authorized")
    if not cfg.allow_model_modification:
        raise LearningDenied("model modification is not authorized")


def assert_synthetic_allowed(cfg: JoroConfig) -> None:
    if not cfg.allow_synthetic:
        raise LearningDenied("synthetic data generation is not authorized")
