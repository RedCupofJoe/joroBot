"""Rules for choosing an intervention.

Levels, least invasive first:

1. retrieval
2. steering
3. inference parameters
4. tool selection
5. workflow
6. reversible activation steering
7. rank-1 weight edit

LoRA training and model surgery are registered research mechanisms. They
are not selected unless ``allow_research`` is set. A hypothesis must name a
registered mechanism. Arbitrary modification code is refused.

Both deployment modes call ``select``. The score is deterministic:

    confidence * usefulness * benefit * reversibility
        / (cost * level * risk)

A candidate with no benefit, or one the failure family does not allow, scores
zero and is dropped. Steering lines must name a task applicability. Duplicate
text and contradictory pairs are removed. At most ``budget`` steering lines
are kept.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..eval.taxonomy import family_of, is_environmental

LEVELS = {
    "retrieval": 1,
    "steering": 2,
    "inference": 3,
    "tool": 4,
    "workflow": 5,
    "activation": 6,
    "rank1": 7,
}
RESEARCH = {"lora_train": 8, "surgery": 9}

# Families that must not produce a weight edit.
_ENVIRONMENT_LEVELS = {
    "knowledge": {"retrieval", "steering"},
    "infrastructure": {"retrieval"},
    "configuration": {"retrieval", "workflow"},
    "permission": {"retrieval"},
    "resource": {"retrieval", "inference"},
    "model": set(LEVELS),
}

_CONTRADICTIONS = (
    frozenset({"be concise", "explain at length"}),
)

_STEERING = {
    "token_cut": "Conclude within the token budget: once an answer is drafted, stop refining and state the final answer.",
    "repetition": "Never restart the same step: if you notice yourself repeating, commit to your current best answer and finish.",
    "wrong": "Before answering, restate the task's exact requirements and verify your solution against every example given.",
    "crash": "Write defensive code: handle empty inputs explicitly and use only the standard library.",
    "timeout": "Choose an O(n log n) or better approach; avoid nested loops over the full input.",
    "instruction_miss": "Restate the requested output format before writing the answer.",
    "tool_misuse": "Use only the tools named in the task and stop when the tool result is enough.",
}


class InterventionError(ValueError):
    """A hypothesis is not a registered intervention."""


@dataclass
class Intervention:
    kind: str
    level: int
    failure_class: str
    applicability: str
    summary: str
    payload: dict
    score: float
    reversible: bool
    benefit: float
    risk: float
    cost: float
    confidence: float = 0.5
    usefulness: float = 0.5
    provenance: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {
            "kind": self.kind,
            "level": self.level,
            "failure_class": self.failure_class,
            "applicability": self.applicability,
            "summary": self.summary,
            "payload": dict(self.payload),
            "score": round(self.score, 4),
            "reversible": self.reversible,
        }


def select(
    failure_counts: dict[str, int],
    *,
    retrieval_hits: dict[str, float] | None = None,
    allow_research: bool = False,
    deployment_mode: str = "standalone",
    budget: int = 4,
) -> list[Intervention]:
    """One best intervention per failure class, then a steering budget.

    ``deployment_mode`` is recorded and does not change the ranking. Plugin
    and standalone runs share this function.
    """

    hits = retrieval_hits or {}
    chosen: list[Intervention] = []
    for failure_class, count in sorted(failure_counts.items()):
        if count <= 0:
            continue
        family = family_of(failure_class)
        best: Intervention | None = None
        for kind in _allowed(family, allow_research):
            candidate = _candidate(kind, failure_class, count, hits.get(failure_class, 0.0), deployment_mode)
            if candidate.score <= 0:
                continue
            if best is None or candidate.score > best.score:
                best = candidate
        if best is not None:
            chosen.append(best)
    return limit_steering(chosen, budget)


def hypothesis_to_intervention(
    kind: str,
    failure_class: str,
    payload: dict,
    *,
    allow_research: bool = False,
) -> Intervention:
    """Accept only a registered mechanism. Refuse raw modification code."""

    if "code" in payload or "modification_code" in payload:
        raise InterventionError("model-generated modification code is not an intervention")
    known = set(LEVELS) | (set(RESEARCH) if allow_research else set())
    if kind not in known:
        raise InterventionError(f"{kind} is not a registered intervention")
    if not payload.get("applicability"):
        raise InterventionError("an intervention needs task applicability")
    family = family_of(failure_class)
    if kind not in _allowed(family, allow_research):
        raise InterventionError(f"{kind} is not allowed for {family} failures")
    level = LEVELS[kind] if kind in LEVELS else RESEARCH[kind]
    summary = str(payload.get("summary") or kind)
    return Intervention(
        kind=kind,
        level=level,
        failure_class=failure_class,
        applicability=str(payload["applicability"]),
        summary=summary,
        payload={key: value for key, value in payload.items() if key != "code"},
        score=1.0,
        reversible=kind != "surgery",
        benefit=0.5,
        risk=0.9 if kind in RESEARCH else 0.2,
        cost=0.5,
        provenance={"source": "hypothesis", "deployment_mode": payload.get("deployment_mode", "")},
    )


def limit_steering(items: list[Intervention], budget: int = 4) -> list[Intervention]:
    """Drop duplicate and contradictory steering, then keep at most ``budget`` lines."""

    return _budget(items, budget)


def wants_weight_edit(
    failure_counts: dict[str, int],
    selected: list[Intervention],
    *,
    experimental: bool,
    direction: bool,
) -> bool:
    """Whether a rank-1 candidate may be built.

    Environmental failures never qualify. Experimental smoke runs still build
    one edit when a model failure or an empty diagnosis produced a direction,
    so the calibrated demo keeps its deferred weight edit.
    """

    if not direction:
        return False
    if failure_counts and all(is_environmental(name) for name in failure_counts):
        return False
    if any(item.kind == "rank1" for item in selected):
        return True
    if experimental or not failure_counts:
        return True
    return False


def _allowed(family: str, allow_research: bool) -> list[str]:
    kinds = _ENVIRONMENT_LEVELS[family]
    ordered = [name for name in LEVELS if name in kinds]
    if allow_research and family == "model":
        ordered.extend(RESEARCH)
    return ordered


def _candidate(
    kind: str,
    failure_class: str,
    count: int,
    retrieval_confidence: float,
    deployment_mode: str,
) -> Intervention:
    level = LEVELS[kind]
    benefit = 0.0
    summary = kind
    payload: dict = {"applicability": failure_class}
    if kind == "retrieval":
        benefit = retrieval_confidence
        summary = "Reuse a stored successful experience"
    elif kind == "steering":
        text = _STEERING.get(failure_class)
        if text:
            benefit = 0.75
            summary = text
            payload = {"text": text, "applicability": failure_class}
    elif kind == "inference":
        benefit = 0.45
        summary = "Lower temperature and cap new tokens for this task"
        payload = {"temperature": 0.2, "max_new_tokens": 512, "applicability": failure_class}
    elif kind == "tool":
        benefit = 0.4 if failure_class == "tool_misuse" else 0.2
        summary = "Restrict tools to the set this task names"
        payload = {"tools": ["read", "search"], "applicability": failure_class}
    elif kind == "workflow":
        benefit = 0.35
        summary = "Insert a check step before the final answer"
        payload = {"steps": ["restate", "answer", "verify"], "applicability": failure_class}
    elif kind == "activation":
        benefit = 0.3
        summary = "Apply a reversible activation hook for this request"
        payload = {"scope": "request", "applicability": failure_class}
    elif kind == "rank1":
        benefit = 0.55
        summary = "Propose a reversible rank-1 edit"
        payload = {"applicability": failure_class}
    confidence = min(1.0, 0.3 + 0.1 * count)
    usefulness = 0.6 if benefit else 0.0
    risk = 0.15 * level
    cost = 0.1 * level
    reversible = kind != "surgery"
    score = 0.0
    if benefit > 0 and payload.get("applicability"):
        score = (confidence * usefulness * benefit * (1.0 if reversible else 0.2)) / (
            max(cost, 0.05) * level * max(risk, 0.05)
        )
    return Intervention(
        kind=kind,
        level=level,
        failure_class=failure_class,
        applicability=failure_class,
        summary=summary,
        payload=payload,
        score=score,
        reversible=reversible,
        benefit=benefit,
        risk=risk,
        cost=cost,
        confidence=confidence,
        usefulness=usefulness,
        provenance={"deployment_mode": deployment_mode, "family": family_of(failure_class)},
    )


def _budget(items: list[Intervention], budget: int) -> list[Intervention]:
    kept: list[Intervention] = []
    seen: set[str] = set()
    steering = 0
    for item in sorted(items, key=lambda candidate: candidate.score, reverse=True):
        if item.kind == "steering":
            text = str(item.payload.get("text") or item.summary).strip()
            key = text.casefold()
            if not text or key in seen or _contradicts(key, seen):
                continue
            if steering >= budget:
                continue
            seen.add(key)
            steering += 1
        kept.append(item)
    return kept


def _contradicts(text: str, seen: set[str]) -> bool:
    folded = text.casefold()
    for group in _CONTRADICTIONS:
        if folded not in group:
            continue
        if any(other in seen for other in group if other != folded):
            return True
    return False
