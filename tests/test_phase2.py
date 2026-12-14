"""Phase 2: shared runtime, SQLite ledger, incremental harvest, promotion recovery."""

import json
import os
import subprocess
from pathlib import Path

from jorobot.config import JoroConfig
from jorobot.harness.opencode import harvest
from jorobot.ledger.schema import empty_state
from jorobot.ledger.store import load_state, save_state
from jorobot.rewriter.registry import (
    ModelIdentity,
    begin_promotion,
    compatible,
    read_pointer,
    recover_promotion,
    write_pointer,
)
from jorobot.runtime import resolve_manifest
from jorobot.harness.server import ROOT

PLUGIN = ROOT / "openchamber" / "plugin" / "index.js"


def test_manifest_names_the_shared_contract(tmp_path: Path):
    install = {
        "mode": "plugin",
        "root": "/opt/jorobot",
        "installation_id": "install-1",
        "python": "/opt/jorobot/.venv/bin/python",
    }
    manifest = resolve_manifest(
        "/work/app",
        install,
        env={},
        model="served-model",
        interpreter=install["python"],
    )
    assert manifest["schema_version"] == 1
    assert manifest["installation_id"] == "install-1"
    assert manifest["deployment_mode"] == "plugin"
    assert manifest["installation_root"] == "/opt/jorobot"
    assert manifest["project_root"] == "/work/app"
    assert manifest["project_id"]
    assert manifest["data_directory"] == "/work/app/.jorobot"
    assert manifest["runtime_interpreter"].endswith("python")
    assert manifest["learning_environment"] == "production"
    assert manifest["model_identity"] == "served-model"
    assert manifest["policy_profile"] == "closed"
    simulated = resolve_manifest("/work/app", install, env={}, simulation=True)
    assert simulated["data_directory"] == "/work/app/.jorobot/simulation"
    assert simulated["learning_environment"] == "simulation"
    assert not (tmp_path / "shared").exists()


def test_python_and_javascript_resolve_the_same_data_directory():
    cases = [
        ["/work/app", None, {}],
        ["/work/app", {"mode": "plugin", "root": "/opt/jorobot"}, {}],
        ["/opt/jorobot", {"mode": "standalone", "root": "/opt/jorobot"}, {}],
        ["/work/app", {"mode": "standalone", "root": "/opt/jorobot"}, {}],
        ["/work/app", {"mode": "plugin", "root": "/opt/jorobot"}, {"JOROBOT_HOME": "/tmp/explicit"}],
    ]
    from jorobot.runtime import ledger_home

    python_homes = [ledger_home(project, install, env) for project, install, env in cases]
    script = """
import { ledgerHome } from %s
const cases = %s
const homes = cases.map(([project, install, env]) => ledgerHome(project, install, env))
console.log(JSON.stringify(homes))
""" % (json.dumps(PLUGIN.as_uri()), json.dumps(cases))
    completed = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        text=True,
        capture_output=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout) == python_homes


def test_existing_json_ledger_migrates_and_stays_authoritative(tmp_path: Path):
    cfg = JoroConfig(home=tmp_path, model="served-model")
    cfg.ensure_dirs()
    original = {
        "sessions": [
            {
                "session_id": "s1",
                "model": "served-model",
                "created_at": "t",
                "transcript_path": "",
                "task_ids": [],
            }
        ],
        "failures": [],
        "diagnoses": [],
        "steering": [
            {
                "steering_id": "st",
                "model": "served-model",
                "text": "keep this line",
                "source": "s1",
                "paired": {},
                "accepted_at": None,
                "active": True,
            }
        ],
        "edits": [],
    }
    cfg.ledger_snapshot.write_text(json.dumps(original))
    loaded = load_state(cfg)
    assert loaded["steering"][0]["text"] == "keep this line"
    backup = json.loads((tmp_path / "state.json.pre-sqlite").read_text())
    assert backup["steering"][0]["text"] == "keep this line"
    assert "_projection" not in backup
    projection = json.loads(cfg.ledger_snapshot.read_text())
    assert projection["_projection"]["authoritative"] == "ledger.sqlite"
    assert projection["_projection"]["writable"] is False
    projection["steering"][0]["text"] = "tampered by a writer"
    cfg.ledger_snapshot.write_text(json.dumps(projection))
    again = load_state(cfg)
    assert again["steering"][0]["text"] == "keep this line"
    again["steering"][0]["text"] = "saved"
    save_state(cfg, again)
    assert json.loads(cfg.ledger_snapshot.read_text())["steering"][0]["text"] == "saved"


def test_corrupt_database_is_recovered_from_the_snapshot(tmp_path: Path):
    cfg = JoroConfig(home=tmp_path, model="served-model")
    state = empty_state()
    state["sessions"].append(
        {
            "session_id": "s1",
            "model": "served-model",
            "created_at": "t",
            "transcript_path": "",
            "task_ids": [],
        }
    )
    save_state(cfg, state)
    (tmp_path / "ledger.sqlite").write_bytes(b"not a database")
    recovered = load_state(cfg)
    assert recovered["sessions"][0]["session_id"] == "s1"
    assert any(path.name.startswith("ledger.sqlite.broken-") for path in tmp_path.iterdir())


def test_new_messages_are_harvested_once(tmp_path: Path):
    cfg = JoroConfig(home=tmp_path, model="demo", allow_transcripts=True)
    cfg.ensure_dirs()
    path = cfg.transcripts / "sess1.json"
    loop = "Let me reconsider the approach. I will try again step by step. "
    path.write_text(
        json.dumps(
            {
                "model": "demo",
                "messages": [{"role": "assistant", "text": loop * 40}],
            }
        )
    )
    state = empty_state()
    first = harvest(cfg, state)
    assert first["sessions"] == 1 and first["failures"] == 1
    second = harvest(cfg, state)
    assert second == {"sessions": 0, "failures": 0, "judged": 0, "failure_counts": {}}
    payload = json.loads(path.read_text())
    payload["messages"].append({"role": "assistant", "id": "m-new", "text": loop * 40})
    path.write_text(json.dumps(payload))
    third = harvest(cfg, state)
    assert third["sessions"] == 0 and third["failures"] == 1
    fourth = harvest(cfg, state)
    assert fourth["failures"] == 0
    assert len(state["failures"]) == 2


def test_idle_agent_transcripts_are_not_experience(tmp_path: Path):
    cfg = JoroConfig(home=tmp_path, model="demo", allow_transcripts=True)
    cfg.ensure_dirs()
    (cfg.transcripts / "idle.json").write_text(
        json.dumps(
            {
                "agent": "jorobot-idle",
                "model": "demo",
                "messages": [{"role": "assistant", "text": "internal learning note"}],
            }
        )
    )
    assert harvest(cfg, empty_state())["sessions"] == 0


def test_interrupted_promotion_restores_the_previous_pointer(tmp_path: Path):
    begin_promotion(tmp_path, "rev-b", "rev-a")
    write_pointer(tmp_path, "rev-b")
    assert recover_promotion(tmp_path) == "rev-a"
    assert read_pointer(tmp_path) == "rev-a"


def test_adapter_compatibility_requires_a_revision():
    shared = dict(
        checkpoint_fingerprint="fp",
        tokenizer="tok",
        architecture="arch",
        chat_template="chat",
        quantization="none",
    )
    left = ModelIdentity("display-name", revision="rev-1", **shared)
    right = ModelIdentity("display-name", revision="rev-2", **shared)
    same = ModelIdentity("other-name", revision="rev-1", **shared)
    unnamed = ModelIdentity("display-name")
    assert compatible(left, same)
    assert not compatible(left, right)
    assert not compatible(left, unnamed)
    assert not compatible(unnamed, ModelIdentity("display-name"))


def test_plugin_registration_is_scoped_to_project_and_host(tmp_path: Path):
    script = r"""
import plugin, { activeRegistrationCount, registrationKey } from %s
let hooks = 0
function ctx(project, host) {
  return {
    location: { directory: project },
    host: { id: host },
    session: { hook: async () => { hooks += 1; return { dispose() { hooks -= 1 } } } },
  }
}
const first = await plugin.setup(ctx("/work/a", "host"))
const duplicate = await plugin.setup(ctx("/work/a", "host"))
const other = await plugin.setup(ctx("/work/b", "host"))
const otherHost = await plugin.setup(ctx("/work/a", "other-host"))
if (hooks !== 3) {
  console.error("hooks " + hooks)
  process.exit(1)
}
if (activeRegistrationCount() !== 3) {
  console.error("count " + activeRegistrationCount())
  process.exit(1)
}
duplicate()
if (activeRegistrationCount() !== 3) {
  console.error("duplicate dispose removed the owner")
  process.exit(1)
}
first()
if (activeRegistrationCount() !== 2) {
  console.error("owner dispose " + activeRegistrationCount())
  process.exit(1)
}
const reloaded = await plugin.setup(ctx("/work/a", "host"))
if (hooks < 3) {
  console.error("reload did not register")
  process.exit(1)
}
process.env.JOROBOT_MODEL = "changed"
const changed = await plugin.setup(ctx("/work/b", "host"))
if (registrationKey("/work/b", "host") !== "/work/b\0host") process.exit(1)
reloaded()
other()
otherHost()
changed()
console.log("ok")
""" % json.dumps(PLUGIN.as_uri())
    env = {key: value for key, value in os.environ.items() if key != "JOROBOT_MODEL"}
    completed = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        text=True,
        capture_output=True,
        check=False,
        env=env,
        cwd=tmp_path,
    )
    assert completed.returncode == 0, completed.stderr
