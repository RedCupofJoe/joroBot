"""Phase 9: SDK, profiles, optional container, and the six-group record."""

from pathlib import Path

import pytest

from jorobot.config import JoroConfig
from jorobot.eval.comparison import GROUPS, run_comparison
from jorobot.ledger.permissions import LearningDenied
from jorobot.profiles import profile_extras
from jorobot.sdk import JoroSDK
from jorobot.harness.server import ROOT


def test_sdk_uses_memory_and_refuses_unauthorized_rollback(tmp_path: Path):
    sdk = JoroSDK(JoroConfig(home=tmp_path, model="served"))
    sdk.submit_experience("fib passed cleanly", applicability="fib")
    found = sdk.retrieve_memory("fib")
    assert found[0]["trust"] == "untrusted"
    diagnosis = sdk.diagnose({"endpoint_down": 2, "wrong": 1})
    assert diagnosis["families"]["endpoint_down"] == "infrastructure"
    assert all(item["kind"] != "rank1" for item in diagnosis["interventions"])
    with pytest.raises(LearningDenied):
        sdk.rollback("served")
    with pytest.raises(LearningDenied):
        sdk.schedule_experiment(dry_run=True)


def test_profiles_are_one_application():
    assert profile_extras("core") == ["ledger"]
    assert profile_extras("plugin") == ["ledger"]
    assert profile_extras("standalone") == ["ledger"]
    assert profile_extras("local") == ["ledger", "local"]
    assert profile_extras("research") == ["ledger", "research"]
    with pytest.raises(KeyError):
        profile_extras("fork")
    makefile = (ROOT / "Makefile").read_text()
    assert "install-core: python-harness" in makefile
    assert "scripts/appctl.py $@" in makefile


def test_container_does_not_bundle_weights_or_the_sandbox():
    container = (ROOT / "Containerfile").read_text()
    quadlet = (ROOT / "deploy/quadlet/jorobot.container").read_text()
    assert "model weights" in container
    assert "safetensors" not in container.lower()
    assert "separate image" in container
    assert "not required" in quadlet
    assert "cuda" not in quadlet


def test_six_group_comparison_is_not_a_proof(tmp_path: Path):
    report = run_comparison(JoroConfig(home=tmp_path, model="fake"))
    assert tuple(report["groups"]) == GROUPS
    assert report["groups"]["D_rank1"]["accuracy"] is None
    assert report["groups"]["E_combined"]["status"] == "unavailable"
    assert report["groups"]["C_steering"]["accuracy"] > report["groups"]["A_static"]["accuracy"]
    assert report["capability_retention"] is None
    assert report["uncertainty"]["m"] == 5
    assert "not evidence" in report["interpretation"]
    assert report["workload"]["device"] == "cpu"
    assert report["workload"]["bank"] == "smoke-v1"
