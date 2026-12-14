"""Six-group comparison on the smoke fixture.

Groups A–F share the five-task fake-backend workload and one seed. Rank-1
groups are unavailable without the local backend. The result records
uncertainty and leaves general capability retention empty when it was not
measured. A finished run is not evidence that learning improved.
"""

from __future__ import annotations

import platform
from typing import Any

from .. import __version__
from ..config import JoroConfig
from ..endpoint.fake import FakeBackend
from ..idle.interventions import select
from .grader import grade_submission
from .paired import paired_test
from .sandbox import FakeSandboxExecutor
from .tasks import load_default_bank

GROUPS = (
    "A_static",
    "B_memory",
    "C_steering",
    "D_rank1",
    "E_combined",
    "F_adaptive",
)
_INTERPRETATION = (
    "This comparison executed the six groups on the smoke fixture. "
    "It is not evidence that learning effectiveness improved."
)


def run_comparison(cfg: JoroConfig | None = None) -> dict[str, Any]:
    """Grade the smoke bank under each group and return the record."""

    config = cfg or JoroConfig()
    tasks = load_default_bank()
    endpoint = FakeBackend(config.model or "fake")
    executor = FakeSandboxExecutor()
    chosen = {item.kind for item in select({"token_cut": 1, "repetition": 1, "wrong": 1})}
    baseline = _grades(endpoint, tasks, executor, config.seed, suffix="")
    steered = _grades(
        endpoint,
        tasks,
        executor,
        config.seed,
        suffix="Conclude within the token budget and verify every example.",
    )
    paired = paired_test([[item] for item in baseline], [[item] for item in steered])
    groups = {
        "A_static": _measured(baseline),
        "B_memory": _measured(baseline, note="retrieval does not change the fake answers"),
        "C_steering": _measured(steered),
        "D_rank1": _unavailable("rank-1 editing needs the local backend"),
        "E_combined": _unavailable("combined weight editing needs the local backend"),
        "F_adaptive": _measured(steered, note="selector chose " + ", ".join(sorted(chosen))),
    }
    return {
        "workload": {
            "bank": "smoke-v1",
            "tasks": len(tasks),
            "seeds": [config.seed],
            "device": "cpu",
            "budget": {"max_tasks": len(tasks), "max_seeds": 1, "max_new_tokens": config.max_new_tokens},
        },
        "software": {"version": __version__},
        "hardware": {"platform": platform.platform(), "machine": platform.machine()},
        "groups": groups,
        "uncertainty": {"delta": paired.delta, "se": paired.se, "m": paired.m},
        "capability_retention": None,
        "interpretation": _INTERPRETATION,
    }


def _grades(endpoint, tasks, executor, seed: int, *, suffix: str) -> list[int]:
    grades = []
    for task in tasks:
        generated = endpoint.generate(
            [{"role": "user", "content": task.prompt}],
            seed=seed,
            system_suffix=suffix,
        )
        grade = grade_submission(
            task,
            generated.text,
            finish_reason=generated.finish_reason,
            executor=executor,
        )
        grades.append(grade.correct)
    return grades


def _measured(grades: list[int], note: str = "") -> dict[str, Any]:
    return {
        "status": "measured",
        "accuracy": sum(grades) / len(grades),
        "grades": grades,
        "note": note,
    }


def _unavailable(reason: str) -> dict[str, Any]:
    return {"status": "unavailable", "accuracy": None, "grades": None, "note": reason}
