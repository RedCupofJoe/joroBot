"""Thirty failure classes in six families.

The five grader labels are model-output classes. Infrastructure,
configuration, knowledge, permission, and resource classes are
environmental. Weight edits are not a response to those families.
"""

from __future__ import annotations

FAMILIES = ("model", "knowledge", "infrastructure", "configuration", "permission", "resource")

TAXONOMY: dict[str, str] = {
    # Model deficiencies. These may justify a model intervention.
    "token_cut": "model",
    "repetition": "model",
    "wrong": "model",
    "incomplete": "model",
    "format_error": "model",
    "hallucination": "model",
    "instruction_miss": "model",
    "tool_misuse": "model",
    "reasoning_loop": "model",
    "crash": "model",
    "timeout": "model",
    # Knowledge gaps. Retrieval or scoped steering, not a weight edit by default.
    "missing_fact": "knowledge",
    "stale_fact": "knowledge",
    "contradiction": "knowledge",
    "retrieval_miss": "knowledge",
    # Infrastructure. Do not edit the model.
    "endpoint_down": "infrastructure",
    "sandbox_unavailable": "infrastructure",
    "transport": "infrastructure",
    "runtime_crash": "infrastructure",
    # Configuration.
    "bad_config": "configuration",
    "model_mismatch": "configuration",
    "template_mismatch": "configuration",
    "quantization_mismatch": "configuration",
    # Permission.
    "permission_denied": "permission",
    "unauthorized_learning": "permission",
    "policy_block": "permission",
    # Resource.
    "quota": "resource",
    "context_overflow": "resource",
    "memory_pressure": "resource",
    "budget_exhausted": "resource",
}


def family_of(failure_class: str) -> str:
    family = TAXONOMY.get(failure_class)
    if family is None:
        raise KeyError(failure_class)
    return family


def is_environmental(failure_class: str) -> bool:
    return family_of(failure_class) != "model"
