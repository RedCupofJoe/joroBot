"""Versioned evaluation banks.

The five-task fake-backend bank is the smoke fixture. It is not a member of
the production profile and cannot promote an intervention. Additional banks
are registered by name; EvalPlus, HumanEval, and property tests stay optional.
"""

from __future__ import annotations

from dataclasses import dataclass

from .tasks import Task, load_default_bank

BANK_VERSION = 1
ROLES = ("discovery", "development", "confirmation", "regression", "safety", "smoke")

_PROFILES: dict[str, dict] = {}


@dataclass(frozen=True)
class EvaluationProfile:
    name: str
    version: int
    mode: str
    banks: dict[str, str]

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "version": self.version,
            "mode": self.mode,
            "banks": dict(self.banks),
        }


def _tiny(task_id: str, function_name: str, expr: str, expected: str, reference: str) -> Task:
    return Task(
        task_id=task_id,
        function_name=function_name,
        prompt=f"TASK_ID:{task_id}\nWrite `{function_name}`.",
        tests=[{"expr": expr, "expected_repr": expected}],
        reference=reference,
    )


def _role_bank(prefix: str) -> list[Task]:
    return [
        _tiny(
            f"{prefix}_add",
            "add",
            "add(1, 2)",
            "3",
            "def add(a, b):\n    return a + b",
        ),
        _tiny(
            f"{prefix}_neg",
            "neg",
            "neg(4)",
            "-4",
            "def neg(n):\n    return -n",
        ),
    ]


_BANKS: dict[str, tuple[str, list[Task]]] = {
    "smoke": ("smoke-v1", []),
    "discovery": ("discovery-v1", _role_bank("discovery")),
    "development": ("development-v1", _role_bank("development")),
    "confirmation": ("confirmation-v1", _role_bank("confirmation")),
    "regression": ("regression-v1", _role_bank("regression")),
    "safety": ("safety-v1", _role_bank("safety")),
}


def bank_version(role: str) -> str:
    if role not in _BANKS:
        raise KeyError(role)
    return _BANKS[role][0]


def load_role_bank(role: str) -> list[Task]:
    """Return the tasks for one role. Smoke is the calibrated five-task fixture."""

    if role == "smoke":
        return list(load_default_bank())
    if role not in _BANKS:
        raise KeyError(role)
    return list(_BANKS[role][1])


def register_profile(profile: EvaluationProfile) -> None:
    _PROFILES[profile.name] = profile.as_dict()


def get_profile(name: str) -> dict:
    if name not in _PROFILES:
        raise KeyError(name)
    return dict(_PROFILES[name])


def production_uses(role: str) -> bool:
    return role in get_profile("production")["banks"]


register_profile(
    EvaluationProfile(
        name="smoke",
        version=BANK_VERSION,
        mode="experimental",
        banks={"smoke": "smoke-v1"},
    )
)
register_profile(
    EvaluationProfile(
        name="production",
        version=BANK_VERSION,
        mode="confirmation",
        banks={
            "discovery": "discovery-v1",
            "development": "development-v1",
            "confirmation": "confirmation-v1",
            "regression": "regression-v1",
            "safety": "safety-v1",
        },
    )
)
