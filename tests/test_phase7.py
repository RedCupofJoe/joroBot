"""Phase 7: the sleep cycle waits, locks, resumes, and stays on CPU."""

from jorobot.config import JoroConfig
from jorobot.harness.server import evaluation_command
from jorobot.idle.cycle import (
    acquire_lease,
    dream_examples,
    release_lease,
    request_cancel,
    resource_plan,
    run_cycle,
    usable_as_confirmation,
)
from jorobot.idle.requests import active_request_count, begin_request, end_request
from jorobot.ledger.permissions import LearningDenied
from jorobot.idle.scheduler import run_if_idle
import json
import pytest


def _runner(_cfg):
    return {"backend": "fake", "accepted": []}


def test_active_request_defers_the_cycle(tmp_path):
    cfg = JoroConfig(home=tmp_path, model="fake", allow_background=True)
    begin_request(cfg, "chat-1")
    assert active_request_count(cfg) == 1
    deferred = run_cycle(cfg, session_runner=_runner)
    assert deferred["status"] == "deferred"
    end_request(cfg, "chat-1")
    finished = run_cycle(cfg, dry_run=True, session_runner=_runner)
    assert finished["status"] == "complete"
    assert finished["resources"]["experiments"] == "cpu"
    assert finished["resources"]["cross_gpu"] is False


def test_a_second_cycle_does_not_start(tmp_path):
    cfg = JoroConfig(home=tmp_path, model="fake", allow_background=True)
    assert acquire_lease(cfg)
    try:
        assert run_cycle(cfg, session_runner=_runner)["status"] == "duplicate"
    finally:
        release_lease(cfg)


def test_cancel_and_dead_owner_recovery(tmp_path):
    cfg = JoroConfig(home=tmp_path, model="fake", allow_background=True)

    def cancel_after_wake(stage: str) -> None:
        if stage == "WAKE":
            request_cancel(cfg)

    cancelled = run_cycle(cfg, session_runner=_runner, on_stage=cancel_after_wake)
    assert cancelled["status"] == "cancelled"
    assert cancelled["stages"] == ["WAKE"]

    lock = cfg.home / "run" / "cycle.lock"
    lock.write_text(json.dumps({"pid": 0, "started": 0}))
    resumed = run_cycle(cfg, session_runner=_runner)
    assert resumed["status"] == "complete"
    assert "WAKE" not in resumed["stages"]
    assert "CONSOLIDATION" in resumed["stages"]


def test_runtime_budget_checkpoints(tmp_path):
    cfg = JoroConfig(home=tmp_path, model="fake", allow_background=True)
    stopped = run_cycle(cfg, session_runner=_runner, max_runtime_s=0)
    assert stopped["status"] == "interrupted"
    assert stopped["stages"] == []
    assert (cfg.home / "run" / "cycle.json").is_file()


def test_synthetic_and_gpu_assignment(tmp_path):
    quiet = JoroConfig(home=tmp_path, model="fake")
    assert dream_examples(quiet) == []
    allowed = JoroConfig(home=tmp_path, model="fake", allow_synthetic=True)
    example = dream_examples(allowed)[0]
    assert example["provenance"]["bank"] == "discovery"
    assert usable_as_confirmation(example) is False
    dual = resource_plan("dual_gpu")
    assert dual["experiments"] == "cuda:0"
    assert dual["validation"] == "cuda:1"
    assert dual["memory"] == "cpu"
    assert dual["cross_gpu"] is False
    assert resource_plan("cpu")["experiments"] == "cpu"


def test_background_still_requires_authorization(tmp_path, monkeypatch):
    cfg = JoroConfig(home=tmp_path, model="fake")
    with pytest.raises(LearningDenied):
        run_if_idle(cfg, dry_run=True)
    monkeypatch.setenv("JOROBOT_SHUTDOWN_LEARNING", "0")
    assert evaluation_command() == []
