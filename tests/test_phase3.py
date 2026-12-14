"""Phase 3: bank separation, statistical assessment, and promotion policy."""

from jorobot.eval.banks import get_profile, load_role_bank, production_uses, register_profile, EvaluationProfile
from jorobot.eval.configuration import artifact_document, digest
from jorobot.eval.external import load_optional_bank, optional_status
from jorobot.eval.paired import paired_test
from jorobot.eval.promotion import BankReport, Evidence, Policy, deploy, promote, reevaluate, rollback
from jorobot.eval.stats import Assessment, assess, required_sample, task_deltas
from jorobot.eval.tasks import load_default_bank


def _assessment(outcome: str, *, reproducible: bool = True, attempt: int = 1) -> Assessment:
    return Assessment(
        outcome=outcome,
        delta=0.4,
        se=0.05,
        ci_low=0.2,
        ci_high=0.6,
        min_effect=0.05,
        adjusted_alpha=0.05,
        required_m=8,
        task_deltas=[0.4, 0.4],
        zero_variance=False,
        seeds_reproducible=reproducible,
        limitation="" if reproducible else "external API generations are not seed-reproducible",
        attempt=attempt,
    )


def _evidence(roles: dict[str, str], *, kind: str = "steering", **kwargs) -> Evidence:
    artifact = artifact_document(kind, {"id": "candidate"})
    banks = {}
    for role, outcome in roles.items():
        banks[role] = BankReport(
            role=role,
            version=f"{role}-v1",
            assessment=_assessment(outcome, reproducible=kwargs.get("reproducible", True)),
            configuration={"model_revision": "rev-1"},
            artifact_digest=digest(artifact),
        )
    kwargs.pop("reproducible", None)
    return Evidence(kind=kind, banks=banks, artifact=artifact, **kwargs)


def test_smoke_bank_is_not_production_evidence():
    smoke = [task.task_id for task in load_role_bank("smoke")]
    assert smoke == [task.task_id for task in load_default_bank()]
    assert smoke == ["fib", "palindrome", "word_stats", "clamp", "slugify"]
    assert not production_uses("smoke")
    assert get_profile("smoke")["mode"] == "experimental"
    assert get_profile("production")["mode"] == "confirmation"
    register_profile(EvaluationProfile("custom", 1, "confirmation", {"confirmation": "confirmation-v1"}))
    assert get_profile("custom")["banks"]["confirmation"] == "confirmation-v1"


def test_discovery_alone_cannot_promote():
    decision = promote(_evidence({"discovery": "improved", "development": "improved"}))
    assert decision.status == "deferred"
    assert "discovery" in decision.reason
    try:
        deploy(decision)
    except ValueError as exc:
        assert "deferred" in str(exc)
    else:
        raise AssertionError("discovery evidence was deployed")


def test_regression_and_safety_failures_quarantine():
    ready = {"confirmation": "improved", "regression": "non_inferior", "safety": "non_inferior"}
    assert promote(_evidence(ready)).status == "validated"
    bad_regression = dict(ready, regression="inferior")
    bad_safety = dict(ready, safety="inferior")
    assert promote(_evidence(bad_regression)).status == "quarantined"
    assert promote(_evidence(bad_safety)).status == "quarantined"


def test_persistent_change_needs_human_approval_unless_policy_allows_it():
    ready = {"confirmation": "improved", "regression": "non_inferior", "safety": "improved"}
    held = promote(_evidence(ready, kind="weight", alpha=0.5, rank=1))
    assert held.status == "human_approval_required"
    approved = promote(_evidence(ready, kind="weight", human_approved=True))
    assert approved.status == "approved"
    assert deploy(approved).status == "deployed"
    automatic = promote(
        _evidence(ready, kind="weight", alpha=0.5, rank=1),
        Policy(automatic_persistent=True, max_alpha=1.0, max_rank=4),
    )
    assert automatic.status == "validated"
    bounded = promote(
        _evidence(ready, kind="weight", alpha=2.0, rank=1),
        Policy(automatic_persistent=True, max_alpha=1.0),
    )
    assert bounded.status == "human_approval_required"


def test_candidate_cannot_set_its_acceptance_threshold():
    ready = {"confirmation": "improved", "regression": "non_inferior", "safety": "non_inferior"}
    loose = promote(_evidence(ready, requested_alpha=0.5))
    strict = promote(_evidence(ready))
    assert loose.status == strict.status == "validated"
    assert loose.provenance["ignored_candidate_criteria"]["requested_alpha"] == 0.5
    assert loose.provenance["policy"]["alpha"] == 0.05


def test_previous_acceptance_is_reevaluated():
    decision = reevaluate(
        {"promotion_status": "accepted"},
        _evidence({"discovery": "improved"}),
    )
    assert decision.status == "deferred"
    assert decision.provenance["previous_status"] == "accepted"


def test_combination_must_be_tested_before_activation():
    ready = {"confirmation": "improved", "regression": "non_inferior", "safety": "non_inferior"}
    decision = promote(_evidence(ready, components=("steer_a", "steer_b"), combination_tested=False))
    assert decision.status == "deferred"
    assert "combination" in decision.reason


def test_zero_variance_is_inconclusive_and_api_seeds_are_recorded():
    perfect = paired_test([[0], [0], [0], [0]], [[1], [1], [1], [1]])
    assert perfect.significant
    assessed = assess(perfect, task_deltas([[0], [0], [0], [0]], [[1], [1], [1], [1]]))
    assert assessed.outcome == "inconclusive"
    assert assessed.zero_variance
    mixed = paired_test([[0, 0], [0, 0], [0, 1]], [[1, 1], [1, 0], [1, 1]])
    mixed_assessment = assess(mixed, task_deltas([[0, 0], [0, 0], [0, 1]], [[1, 1], [1, 0], [1, 1]]), comparisons=2)
    assert mixed_assessment.outcome in {"improved", "non_inferior", "inconclusive"}
    assert mixed_assessment.ci_low < mixed.delta < mixed_assessment.ci_high
    assert required_sample(mixed.delta, mixed.se, mixed.m) >= 2
    ready = {"confirmation": "improved", "regression": "non_inferior", "safety": "non_inferior"}
    api = _evidence(ready, reproducible=False)
    decision = promote(api)
    assert decision.status == "human_approval_required"
    assert decision.provenance["banks"]["confirmation"]["limitation"]
    repeated = promote(_evidence(ready, attempt=4))
    assert repeated.status == "deferred"
    assert rollback(decision).status == "rolled_back"


def test_optional_evaluators_are_not_required():
    status = optional_status()
    assert set(status) == {"evalplus", "humaneval", "hypothesis", "scipy"}
    missing = load_optional_bank("evalplus")
    assert missing["available"] in {True, False}
    assert missing["tasks"] == [] or missing["available"]
