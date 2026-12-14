"""The PatternFly console reads the ledger and stays inside its files."""

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from jorobot.harness.console import build_server, ledger_view, resolve_static
from jorobot.harness.server import ROOT, harness_command


@pytest.fixture
def console(tmp_path: Path):
    state = {
        "sessions": [{}],
        "failures": [{}, {}],
        "diagnoses": [{"summary": "Steering fixed the loop."}],
        "steering": [
            {
                "steering_id": "s1",
                "model": "fake",
                "text": "finish the function",
                "active": True,
            }
        ],
        "edits": [
            {
                "edit_id": "e1",
                "model": "fake",
                "status": "withdrawn",
                "target_tensors": ["model.layers.0.mlp.down_proj"],
                "reason": "below threshold",
            }
        ],
    }
    ledger = tmp_path / "state.json"
    ledger.write_text(json.dumps(state))
    server = build_server(
        "127.0.0.1",
        0,
        opencode_url="http://127.0.0.1:1",
        ledger_path=ledger,
        static_dir=tmp_path / "missing-ui",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        thread.join(timeout=5)


def test_console_reads_the_ledger_and_serves_the_brand(console):
    port = console.server_address[1]
    base = f"http://127.0.0.1:{port}"
    with urllib.request.urlopen(f"{base}/api/ledger") as response:
        body = json.loads(response.read())
    assert body["sessions"] == 1
    assert body["failures"] == 2
    assert body["steering"][0]["text"] == "finish the function"
    assert body["steering"][0]["active"] is True
    assert body["edits"][0]["status"] == "withdrawn"
    assert body["edits"][0]["target"] == "model.layers.0.mlp.down_proj"
    assert body["latest_summary"] == "Steering fixed the loop."

    with urllib.request.urlopen(f"{base}/") as response:
        html = response.read().decode()
    assert "pf-v6-theme-dark" in html
    assert "JoroBot" in html
    assert "#ffe14a" in html
    assert "#000000" in html

    with urllib.request.urlopen(f"{base}/jorobot-logo.png") as response:
        assert response.read().startswith(b"\x89PNG")

    with pytest.raises(urllib.error.HTTPError) as caught:
        urllib.request.urlopen(f"{base}/api/opencode/session")
    assert caught.value.code == 502


def test_static_paths_cannot_leave_the_ui(tmp_path: Path):
    secret = tmp_path / "secret.txt"
    secret.write_text("root-secret")
    ui = tmp_path / "ui"
    ui.mkdir()
    (ui / "index.html").write_text("<title>JoroBot</title>")
    assert resolve_static(ui, "/index.html") == (ui / "index.html").resolve()
    assert resolve_static(ui, "/../../secret.txt") is None
    assert resolve_static(ui, "/%2e%2e/secret.txt") is None
    logo = resolve_static(tmp_path / "missing", "/jorobot-logo.png")
    assert logo == (ROOT / "assets" / "jorobot-logo.png").resolve()


def test_missing_ledger_is_an_empty_view(tmp_path: Path):
    view = ledger_view(tmp_path / "state.json")
    assert view["sessions"] == 0
    assert view["steering"] == []


def test_default_start_serves_the_patternfly_harness():
    command = harness_command()
    assert command[0]
    assert command[-1].endswith("serve_harness.py")
    assert "opencode" not in command[1]
