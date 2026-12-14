"""Deterministic promotion. The model judge does not call this.

Discovery or smoke evidence cannot validate an intervention. A regression
or safety failure quarantines it. Weight and inference-parameter changes
stay at human approval unless a bounded automatic policy is on. Fields on
the evidence that try to set the acceptance threshold are ignored.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .configuration import digest, same_artifact
from .stats import Assessment

PROMOTABLE = frozenset({"validated", "approved"})
BLOCKED = frozenset({"withdrawn", "quarantined", "deferred", "human_approval_required", "rolled_back"})


@dataclass(frozen=True)
class Policy:
    min_effect: float = 0.05
    alpha: float = 0.05
    noninferiority_margin: float = 0.05
    max_attempts: int = 3
    automatic_persistent: bool = False
    max_alpha: float = 1.0
    max_rank: int = 4


@dataclass
class BankReport:
    role: str
    version: str
    assessment: Assessment
    configuration: dict
    artifact_digest: str


@dataclass
class Evidence:
    kind: str
    banks: dict[str, BankReport]
    artifact: dict
    components: tuple[str, ...] = ()
    combination_tested: bool = True
    human_approved: bool = False
    requested_alpha: float | None = None
    alpha: float = 0.5
    rank: int = 1
    attempt: int = 1

    @property
    def persistent(self) -> bool:
        return self.kind in {"weight", "parameter"}


@dataclass
class PromotionDecision:
    status: str
    reason: str
    provenance: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"status": self.status, "reason": self.reason, "provenance": self.provenance}


def promote(evidence: Evidence, policy: Policy | None = None) -> PromotionDecision:
    """Return one status. Candidate-supplied thresholds are not read."""

    rules = policy or Policy()
    provenance = _provenance(evidence, rules)
    if evidence.requested_alpha is not None:
        provenance["ignored_candidate_criteria"] = {"requested_alpha": evidence.requested_alpha}
    roles = set(evidence.banks)
    if not roles or roles <= {"discovery", "development", "smoke"}:
        return _decision("deferred", "discovery evidence cannot promote an intervention", provenance)
    if len(evidence.components) > 1 and not evidence.combination_tested:
        return _decision(
            "deferred",
            "individually accepted interventions were not tested as a combination",
            provenance,
        )
    if evidence.attempt > rules.max_attempts:
        return _decision("deferred", "repeated testing without new evidence", provenance)
    if not _artifact_matches(evidence):
        return _decision("deferred", "the scored configuration is not the deployment artifact", provenance)
    for role in ("regression", "safety"):
        guard = _guard(evidence, role)
        if guard == "inferior":
            return _decision("quarantined", "regression or safety evidence failed", provenance)
        if guard is not None:
            return _decision("deferred", f"{role} evidence is {guard}", provenance)
    confirmation = evidence.banks.get("confirmation")
    if confirmation is None:
        return _decision("deferred", "confirmation evidence is missing", provenance)
    outcome = confirmation.assessment.outcome
    if outcome == "inferior":
        return _decision("withdrawn", "confirmation evidence shows a paired loss", provenance)
    if outcome != "improved":
        return _decision("deferred", f"confirmation evidence is {outcome}", provenance)
    if any(not report.assessment.seeds_reproducible for report in evidence.banks.values()):
        if evidence.human_approved:
            return _decision("approved", "operator approved evidence that is not seed-reproducible", provenance)
        return _decision(
            "human_approval_required",
            "external API results are not seed-reproducible",
            provenance,
        )
    if evidence.persistent and not _persistent_allowed(evidence, rules):
        if evidence.human_approved:
            return _decision("approved", "operator approved a persistent change", provenance)
        return _decision(
            "human_approval_required",
            "persistent parameter changes require human approval",
            provenance,
        )
    if evidence.human_approved:
        return _decision("approved", "operator approved the validated intervention", provenance)
    return _decision("validated", "confirmation, regression, and safety evidence passed", provenance)


def deploy(decision: PromotionDecision) -> PromotionDecision:
    if decision.status not in PROMOTABLE:
        raise ValueError(f"{decision.status} cannot be deployed")
    return PromotionDecision("deployed", decision.reason, dict(decision.provenance))


def rollback(decision: PromotionDecision) -> PromotionDecision:
    return PromotionDecision("rolled_back", decision.reason, dict(decision.provenance))


def reevaluate(previous: dict, evidence: Evidence, policy: Policy | None = None) -> PromotionDecision:
    """Score stored evidence again. The previous status is not an input to the rule."""

    decision = promote(evidence, policy)
    provenance = dict(decision.provenance)
    provenance["previous_status"] = previous.get("promotion_status") or previous.get("status")
    return PromotionDecision(decision.status, decision.reason, provenance)


def _persistent_allowed(evidence: Evidence, policy: Policy) -> bool:
    if not policy.automatic_persistent:
        return False
    return evidence.alpha <= policy.max_alpha and evidence.rank <= policy.max_rank


def _guard(evidence: Evidence, role: str) -> str | None:
    report = evidence.banks.get(role)
    if report is None:
        return "missing"
    if report.assessment.outcome == "inferior":
        return "inferior"
    if report.assessment.outcome not in {"improved", "non_inferior"}:
        return report.assessment.outcome
    return None


def _artifact_matches(evidence: Evidence) -> bool:
    for report in evidence.banks.values():
        if report.role in {"discovery", "development", "smoke"}:
            continue
        if not report.artifact_digest:
            return False
        if not same_artifact(report.artifact_digest, evidence.artifact):
            return False
    return True


def _provenance(evidence: Evidence, policy: Policy) -> dict:
    return {
        "policy": {
            "min_effect": policy.min_effect,
            "alpha": policy.alpha,
            "noninferiority_margin": policy.noninferiority_margin,
            "max_attempts": policy.max_attempts,
            "automatic_persistent": policy.automatic_persistent,
            "max_alpha": policy.max_alpha,
            "max_rank": policy.max_rank,
        },
        "kind": evidence.kind,
        "artifact": digest(evidence.artifact),
        "banks": {
            role: {
                "version": report.version,
                "outcome": report.assessment.outcome,
                "delta": report.assessment.delta,
                "ci": [report.assessment.ci_low, report.assessment.ci_high],
                "limitation": report.assessment.limitation,
                "configuration": digest(report.configuration),
            }
            for role, report in evidence.banks.items()
        },
    }


def _decision(status: str, reason: str, provenance: dict) -> PromotionDecision:
    return PromotionDecision(status, reason, provenance)
