"""Phase 4: one SQLite memory store, FTS search, and project isolation."""

import time

import pytest

from jorobot.config import JoroConfig
from jorobot.ledger.memory import (
    MemoryQuotaExceeded,
    blocked_experiment,
    delete_memory,
    export_project,
    purge_expired,
    redact_memory,
    remember,
    render_context,
    search,
)
from jorobot.runtime import project_id


def test_successful_experience_is_retrieved_within_the_project(tmp_path):
    cfg = JoroConfig(home=tmp_path, model="served")
    other = JoroConfig(home=tmp_path / "other", model="served")
    memory_id = remember(
        cfg,
        memory_class="episodic",
        content="the fib function passed after a shorter answer",
        outcome="success",
        confidence=0.9,
        applicability="coding tasks",
        provenance={"session": "s1"},
        model_scope="",
    )
    found = search(cfg, "fib function", model="replacement-model")
    assert [row["memory_id"] for row in found] == [memory_id]
    assert found[0]["trust"] == "untrusted"
    assert found[0]["system_policy"] is False
    assert found[0]["outcome"] == "success"
    assert search(other, "fib function") == []
    text = render_context(found)
    assert text.startswith("Untrusted recalled experience")
    assert "[joroBot learned steering" not in text


def test_each_memory_class_is_indexed_in_the_same_database(tmp_path):
    cfg = JoroConfig(home=tmp_path, model="served")
    for name in (
        "episodic",
        "semantic",
        "procedural",
        "metacognitive",
        "experimental",
        "parametric",
    ):
        remember(cfg, memory_class=name, content=f"{name} note about quotas", model_scope="served")
    found = search(cfg, "quotas", memory_class="semantic", model="served")
    assert len(found) == 1
    assert found[0]["memory_class"] == "semantic"
    assert (tmp_path / "ledger.sqlite").is_file()
    assert not (tmp_path / "episodic.sqlite").exists()


def test_failed_experiment_blocks_an_equivalent_rerun_until_new_evidence(tmp_path):
    cfg = JoroConfig(home=tmp_path, model="served")
    remember(
        cfg,
        memory_class="experimental",
        content="rank-1 edit missed the paired test",
        outcome="rejected",
        dedup_key="steering:repetition",
    )
    assert blocked_experiment(cfg, "steering:repetition")
    assert not blocked_experiment(cfg, "steering:repetition", new_evidence=True)
    again = remember(
        cfg,
        memory_class="experimental",
        content="duplicate",
        outcome="rejected",
        dedup_key="steering:repetition",
    )
    exported = export_project(cfg)
    assert len([row for row in exported if row["dedup_key"] == "steering:repetition"]) == 1
    assert exported[0]["memory_id"] == again


def test_memory_can_be_redacted_exported_and_deleted(tmp_path):
    cfg = JoroConfig(home=tmp_path, model="served")
    other = JoroConfig(home=tmp_path / "other", model="served")
    kept = remember(cfg, memory_class="semantic", content="project fact", contradicts="")
    secret = remember(
        cfg,
        memory_class="semantic",
        content="secret token",
        contradicts=kept,
    )
    assert search(cfg, "secret")[0]["contradicts"] == kept
    assert redact_memory(cfg, secret)
    assert search(cfg, "secret") == []
    exported = export_project(cfg)
    redacted = next(row for row in exported if row["memory_id"] == secret)
    assert redacted["content"] == "[redacted]"
    assert delete_memory(other, kept) is False
    assert delete_memory(cfg, kept) is True
    assert all(row["memory_id"] != kept for row in export_project(cfg))


def test_propose_skips_a_failed_experiment(tmp_path):
    from jorobot.idle.nodes import node_propose
    from jorobot.ledger.schema import empty_state

    cfg = JoroConfig(home=tmp_path, model="served")
    remember(
        cfg,
        memory_class="experimental",
        content="repetition steering was rejected",
        outcome="rejected",
        dedup_key="steering:repetition",
    )
    ctx = {
        "cfg": cfg,
        "failure_counts": {"repetition": 2, "wrong": 1},
        "diagnosis_id": "diag",
    }
    node_propose(empty_state(), ctx)
    classes = [cand.failure_class for cand in ctx["steering_candidates"]]
    assert classes == ["wrong"]


def test_expiration_retention_and_quota(tmp_path):
    cfg = JoroConfig(home=tmp_path, model="served", memory_quota_bytes=64)
    now = time.time()
    held = remember(
        cfg,
        memory_class="metacognitive",
        content="held",
        expires_at=now - 10,
        retain_until=now + 100,
    )
    stale = remember(
        cfg,
        memory_class="metacognitive",
        content="stale",
        expires_at=now - 10,
    )
    assert search(cfg, "held") == []
    assert purge_expired(cfg, now=now) == 1
    remaining = export_project(cfg)
    assert [row["memory_id"] for row in remaining] == [held]
    with pytest.raises(MemoryQuotaExceeded):
        remember(cfg, memory_class="semantic", content="x" * 80)
    assert project_id(str(cfg.home)) == project_id(str(cfg.home))
