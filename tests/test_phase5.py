"""Phase 5: intervention selection stays independent of the promoter."""

import pytest

from jorobot.eval.taxonomy import FAMILIES, TAXONOMY, family_of, is_environmental
from jorobot.idle.interventions import (
    Intervention,
    InterventionError,
    hypothesis_to_intervention,
    limit_steering,
    select,
    wants_weight_edit,
)
from jorobot.idle.nodes import node_propose
from jorobot.ledger.schema import empty_state
from jorobot.config import JoroConfig
from jorobot.rewriter.vectors import ContrastDirection
import numpy as np


def test_taxonomy_has_thirty_classes_across_families():
    assert len(TAXONOMY) == 30
    assert set(TAXONOMY.values()) == set(FAMILIES)
    assert family_of("wrong") == "model"
    assert is_environmental("endpoint_down")
    assert is_environmental("quota")
    assert is_environmental("permission_denied")
    assert not is_environmental("token_cut")


def test_selector_picks_steering_for_model_failures_and_not_edits_for_environment():
    model = select({"wrong": 2, "token_cut": 1, "repetition": 1})
    kinds = {item.failure_class: item.kind for item in model}
    assert kinds == {"wrong": "steering", "token_cut": "steering", "repetition": "steering"}
    assert all(item.applicability == item.failure_class for item in model)
    plugin = select({"wrong": 2}, deployment_mode="plugin")
    standalone = select({"wrong": 2}, deployment_mode="standalone")
    assert [(item.kind, item.summary, round(item.score, 6)) for item in plugin] == [
        (item.kind, item.summary, round(item.score, 6)) for item in standalone
    ]
    environment = select({"endpoint_down": 3, "quota": 1, "bad_config": 1})
    assert environment
    assert all(item.kind != "rank1" for item in environment)
    assert wants_weight_edit(
        {"endpoint_down": 3},
        environment,
        experimental=True,
        direction=True,
    ) is False


def test_retrieval_wins_when_a_successful_experience_exists():
    chosen = select({"wrong": 1}, retrieval_hits={"wrong": 0.95})
    assert chosen[0].kind == "retrieval"
    assert chosen[0].level == 1


def test_steering_is_scoped_budgeted_and_not_contradictory():
    def line(text: str, score: float) -> Intervention:
        return Intervention(
            kind="steering",
            level=2,
            failure_class="wrong",
            applicability="wrong",
            summary=text,
            payload={"text": text, "applicability": "wrong"},
            score=score,
            reversible=True,
            benefit=0.5,
            risk=0.2,
            cost=0.2,
        )

    kept = limit_steering(
        [
            line("Be concise", 0.9),
            line("Be concise", 0.8),
            line("Explain at length", 0.7),
            line("Check the examples", 0.6),
        ],
        budget=2,
    )
    texts = [item.summary for item in kept]
    assert texts == ["Be concise", "Check the examples"]


def test_hypotheses_must_use_a_registered_mechanism():
    with pytest.raises(InterventionError):
        hypothesis_to_intervention("surgery", "wrong", {"applicability": "wrong", "summary": "cut"})
    with pytest.raises(InterventionError):
        hypothesis_to_intervention(
            "steering",
            "wrong",
            {"applicability": "wrong", "code": "import os"},
        )
    with pytest.raises(InterventionError):
        hypothesis_to_intervention("rank1", "endpoint_down", {"applicability": "endpoint_down"})
    made = hypothesis_to_intervention(
        "inference",
        "timeout",
        {"applicability": "timeout", "summary": "cap tokens"},
    )
    assert made.kind == "inference"
    assert made.level == 3


def test_environment_failure_does_not_propose_a_weight_edit(tmp_path):
    cfg = JoroConfig(home=tmp_path, model="served", evaluation_mode="experimental")
    direction = ContrastDirection(
        layer=0,
        vector=np.ones(4) / 2,
        separation=1.0,
        label_fail="failing",
        label_ok="passing",
    )
    ctx = {
        "cfg": cfg,
        "failure_counts": {"endpoint_down": 2},
        "diagnosis_id": "diag",
        "direction": direction,
        "endpoint": object(),
    }
    state = node_propose(empty_state(), ctx)
    assert state["edits"] == []
    assert all(item["kind"] != "rank1" for item in ctx["interventions"])
