"""Phase 6: direct factors, reversible hooks, and checked deployment."""

from pathlib import Path

import numpy as np
import pytest

from jorobot.rewriter.activations import (
    contrast_direction,
    held_out_alignment,
    mark_evidence,
    summarize_trajectory,
)
from jorobot.rewriter.delta import rank1_delta
from jorobot.rewriter.deploy import deploy_adapter, seal_checkpoint, vllm_available
from jorobot.rewriter.factors import (
    consolidate_factors,
    dense_reference,
    intermediate_bytes,
    rank1_factors,
)
from jorobot.rewriter.hooks import HookSession, _RecordingModule, steer_activation
from jorobot.rewriter.registry import ModelIdentity
from jorobot.rewriter.strength import choose_alpha, optuna_available


def test_rank1_factors_match_the_dense_delta():
    rng = np.random.default_rng(0)
    weight = rng.normal(size=(32, 16))
    direction = rng.normal(size=32)
    factor_a, factor_b = rank1_factors(weight, direction, 0.5)
    assert factor_a.shape == (1, 16)
    assert factor_b.shape == (32, 1)
    dense = rank1_delta(weight, direction, 0.5)
    assert np.allclose(factor_b @ factor_a, dense)
    with pytest.raises(ValueError):
        rank1_factors(weight, np.zeros(32), 0.5)


def test_consolidation_matches_dense_svd_and_uses_less_memory():
    rng = np.random.default_rng(1)
    pairs = []
    for _ in range(2):
        factor_b = rng.normal(size=(64, 1))
        factor_a = rng.normal(size=(1, 32))
        pairs.append((factor_a, factor_b))
    rank, factor_b, factor_a, explained = consolidate_factors(pairs, tol=1e-8, rank_max=4)
    reference = dense_reference(pairs)
    assert rank <= 2
    assert explained > 0.999
    assert np.allclose(factor_b @ factor_a, reference, atol=1e-8)
    usage = intermediate_bytes(256, 256, rank=2)
    assert usage["factors"] < usage["dense"]
    full = [(np.eye(8), np.eye(8))]
    with pytest.raises(ValueError, match="rank"):
        consolidate_factors(full, rank_max=2)


def test_activation_summaries_drop_token_tensors_and_stay_correlational():
    shift = np.zeros(8)
    shift[0] = 5.0

    def pair(seed: int):
        local = np.random.default_rng(seed)
        base = [local.normal(scale=0.1, size=(6, 8)) for _ in range(3)]
        failing_layers = [layer.copy() for layer in base]
        failing_layers[1] = failing_layers[1] + shift
        failing_summary = summarize_trajectory(seed, "fail", failing_layers)
        passing_summary = summarize_trajectory(seed, "ok", base)
        assert failing_summary.layers[0].mean.nbytes < failing_layers[0].nbytes
        return failing_summary, passing_summary

    pairs = [pair(seed) for seed in (1, 2, 3)]
    failing = [item[0] for item in pairs]
    passing = [item[1] for item in pairs]
    direction = contrast_direction(failing, passing)
    assert direction is not None
    assert direction.layer == 1
    assert direction.provenance["evidence"] == "correlation"
    assert set(direction.provenance["seeds"]) == {1, 2, 3}
    held_fail, held_ok = pair(9)
    held_fail = [held_fail]
    held_ok = [held_ok]
    assert held_out_alignment(direction, held_fail, held_ok) > 0.9
    assert mark_evidence(direction, improved=True, regressed=False) == "causal"
    assert mark_evidence(direction, improved=True, regressed=True) == "correlation"


def test_activation_hook_is_removed_when_the_request_fails():
    module = _RecordingModule()
    hidden = np.ones((2, 4))
    vector = np.array([1.0, 0.0, 0.0, 0.0])
    changed = None
    with pytest.raises(RuntimeError, match="boom"):
        with HookSession() as session:
            steer_activation(module, vector, 0.5, session)
            changed = module.forward(hidden)
            raise RuntimeError("boom")
    assert changed is not None and not np.allclose(changed, hidden)
    assert np.allclose(module.forward(hidden), hidden)
    assert session.closed


def test_strength_is_chosen_on_development_data():
    chosen = choose_alpha(
        lambda alpha: -abs(alpha - 0.55),
        lambda alpha: -abs(alpha - 0.1),
        low=0.1,
        high=1.0,
        steps=5,
    )
    assert chosen["alpha"] == pytest.approx(0.55)
    assert chosen["confirmation"] != chosen["development"]
    assert isinstance(optuna_available(), bool)


def test_checkpoint_stays_immutable_and_failed_deploy_rolls_back(tmp_path: Path):
    checkpoint = tmp_path / "model.safetensors"
    seal_checkpoint(checkpoint, b"base-weights")
    with pytest.raises(ValueError, match="immutable"):
        seal_checkpoint(checkpoint, b"rewritten")
    assert checkpoint.read_bytes() == b"base-weights"

    identity = ModelIdentity(
        "served",
        revision="rev-1",
        checkpoint_fingerprint="fp",
        tokenizer="tok",
        architecture="arch",
        chat_template="chat",
        quantization="none",
    )
    other = ModelIdentity(
        "served",
        revision="rev-2",
        checkpoint_fingerprint="fp",
        tokenizer="tok",
        architecture="arch",
        chat_template="chat",
        quantization="none",
    )
    store = tmp_path / "adapter"
    with pytest.raises(ValueError, match="compatible"):
        deploy_adapter(
            store,
            artifact_id="edit-b",
            adapter=other,
            target=identity,
            production_model="served",
            category="rank1",
            parts=["edit-b"],
            composition_tested=True,
        )
    with pytest.raises(ValueError, match="production model"):
        deploy_adapter(
            store,
            artifact_id="edit-a",
            adapter=identity,
            target=identity,
            production_model="opencode-picked-something-else",
            category="rank1",
            parts=["edit-a"],
            composition_tested=True,
        )
    assert not (store / "deployed.json").exists()
    with pytest.raises(ValueError, match="composition"):
        deploy_adapter(
            store,
            artifact_id="mix",
            adapter=identity,
            target=identity,
            production_model="served",
            category="rank1",
            parts=["a", "b"],
            composition_tested=False,
        )
    deployed = deploy_adapter(
        store,
        artifact_id="edit-a",
        adapter=identity,
        target=identity,
        production_model="served",
        category="rank1",
        parts=["edit-a"],
        composition_tested=True,
    )
    assert deployed == "edit-a"
    assert checkpoint.read_bytes() == b"base-weights"
    assert vllm_available() in {True, False}
