"""Phase 8: console views read the ledger and do not invent zeros."""

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

from jorobot.config import JoroConfig
from jorobot.harness.console import build_server
from jorobot.harness.opencode import harvest
from jorobot.ledger.memory import remember
from jorobot.ledger.schema import empty_state


def _server(tmp_path: Path):
    server = build_server(
        "127.0.0.1",
        0,
        opencode_url="http://127.0.0.1:1",
        ledger_path=tmp_path / "state.json",
        static_dir=tmp_path / "missing-ui",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def test_history_does_not_present_missing_metrics_as_zero(tmp_path: Path):
    server, thread = _server(tmp_path)
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{server.server_address[1]}/api/history") as response:
            body = json.loads(response.read())
        assert body["targeted_accuracy"] is None
        assert body["learning_compute"] is None
        assert body["capability_retention"] is None
        assert body["acceptance_rate"] is None
    finally:
        server.shutdown()
        thread.join(timeout=5)


def test_approval_requires_origin_and_memory_is_searchable(tmp_path: Path):
    remember(
        JoroConfig(home=tmp_path, model="served"),
        memory_class="episodic",
        content="fib passed cleanly",
        outcome="success",
    )
    (tmp_path / "state.json").write_text(
        json.dumps(
            {
                "edits": [
                    {
                        "edit_id": "edit-1",
                        "model": "served",
                        "status": "proposed",
                        "promotion_status": "human_approval_required",
                        "kind": "rank1",
                        "reason": "needs a person",
                        "simulated": False,
                    }
                ]
            }
        )
    )
    server, thread = _server(tmp_path)
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        bare = urllib.request.Request(
            base + "/api/experiments/decide",
            data=json.dumps({"id": "edit-1", "decision": "approve"}).encode(),
            method="POST",
        )
        try:
            urllib.request.urlopen(bare)
        except urllib.error.HTTPError as exc:
            assert exc.code == 403
        else:
            raise AssertionError("missing origin was accepted")
        approved = urllib.request.Request(
            base + "/api/experiments/decide",
            data=json.dumps({"id": "edit-1", "decision": "approve"}).encode(),
            method="POST",
            headers={"Origin": base, "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(approved) as response:
            assert json.loads(response.read())["approval"] == "approve"
        with urllib.request.urlopen(base + "/api/memory?q=fib&limit=20") as response:
            rows = json.loads(response.read())["rows"]
        assert rows[0]["content"].startswith("fib passed")
        assert rows[0]["trust"] == "untrusted"
        with urllib.request.urlopen(base + "/api/overview") as response:
            overview = json.loads(response.read())
        assert overview["sleep_cycle"] == "unavailable"
    finally:
        server.shutdown()
        thread.join(timeout=5)


def test_private_session_is_not_harvested(tmp_path: Path):
    cfg = JoroConfig(home=tmp_path, model="demo", allow_transcripts=True)
    cfg.ensure_dirs()
    (cfg.home / "private_sessions.json").write_text(json.dumps({"ids": ["secret"]}))
    (cfg.transcripts / "secret.json").write_text(
        json.dumps({"model": "demo", "messages": [{"role": "assistant", "text": "hidden"}]})
    )
    assert harvest(cfg, empty_state())["sessions"] == 0
