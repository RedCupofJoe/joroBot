"""Plugin and standalone installs share OpenCode's provider setup."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jorobot.harness.install import (  # noqa: E402
    ROOT,
    InstallError,
    choose_mode,
    detected_hosts,
    install_auto,
    install_plugin,
    install_standalone,
    next_steps,
    opencode_plugin_dir,
    uninstall_plugin,
)

PLUGIN = ROOT / "openchamber" / "plugin" / "index.js"


def test_repo_plugin_is_the_openchamber_package():
    linked = ROOT / ".opencode" / "plugins" / "jorobot" / "index.js"
    assert linked.is_file()
    assert linked.resolve() == PLUGIN.resolve()
    text = PLUGIN.read_text()
    assert 'id: "jorobot"' in text
    assert 'from "@opencode/plugin"' not in text
    manifest = json.loads((ROOT / "openchamber" / "package.json").read_text())
    assert manifest["openchamber"]["contributes"]["opencodePlugin"] == "plugin"


def test_plugin_install_links_and_leaves_opencode_json_alone(tmp_path):
    config = tmp_path / "config"
    opencode_json = config / "opencode" / "opencode.json"
    opencode_json.parent.mkdir(parents=True)
    sentinel = '{"plugins":["keep-me"],"secret":"do-not-touch"}\n'
    opencode_json.write_text(sentinel)

    text = install_plugin(ROOT, config)

    link = opencode_plugin_dir(config)
    assert link.is_symlink()
    assert link.resolve() == (ROOT / "openchamber" / "plugin").resolve()
    record = json.loads((config / "jorobot" / "install.json").read_text())
    assert record["mode"] == "plugin"
    assert record["root"] == str(ROOT.resolve())
    assert Path(record["python"]).is_file()
    assert opencode_json.read_text() == sentinel
    assert "opencode auth login" in text
    assert "/models" in text
    assert str(ROOT / "openchamber") in text

    again = install_plugin(ROOT, config)
    assert "opencode auth login" in again
    assert link.is_symlink()


def test_plugin_install_refuses_to_replace_a_real_directory(tmp_path):
    config = tmp_path / "config"
    occupied = opencode_plugin_dir(config)
    occupied.mkdir(parents=True)
    marker = occupied / "keep.js"
    marker.write_text("user plugin\n")
    try:
        install_plugin(ROOT, config)
    except InstallError as exc:
        assert "not a symlink" in str(exc)
    else:
        raise AssertionError("expected InstallError")
    assert marker.read_text() == "user plugin\n"
    assert not (config / "jorobot" / "install.json").exists()


def test_standalone_record_does_not_register_a_global_plugin(tmp_path, monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda _name: "/usr/bin/opencode")
    text = install_standalone(ROOT, tmp_path)
    record = json.loads((tmp_path / "jorobot" / "install.json").read_text())
    assert record["mode"] == "standalone"
    assert not opencode_plugin_dir(tmp_path).exists()
    assert "make start" in text
    assert "opencode auth login" in text
    assert "4747" in text


def test_standalone_reports_the_official_opencode_install(tmp_path, monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    try:
        install_standalone(ROOT, tmp_path)
    except InstallError as exc:
        message = str(exc)
    else:
        raise AssertionError("expected InstallError")
    assert "brew install anomalyco/tap/opencode-v2" in message
    assert "https://opencode.ai/v2/install" in message
    assert json.loads((tmp_path / "jorobot" / "install.json").read_text())["mode"] == "standalone"


def test_uninstall_plugin_removes_only_our_link(tmp_path):
    install_plugin(ROOT, tmp_path)
    message = uninstall_plugin(ROOT, tmp_path)
    assert "Removed" in message
    assert not opencode_plugin_dir(tmp_path).exists()
    assert not (tmp_path / "jorobot" / "install.json").exists()

    other = tmp_path / "elsewhere"
    other.mkdir()
    link = opencode_plugin_dir(tmp_path)
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(other, target_is_directory=True)
    try:
        uninstall_plugin(ROOT, tmp_path)
    except InstallError as exc:
        assert "different plugin" in str(exc)
    else:
        raise AssertionError("expected InstallError")
    assert link.is_symlink()


def test_ledger_home_follows_the_install_mode():
    node = shutil.which("node")
    if node is None:
        return
    script = """
import { ledgerHome, idleCharter } from %s
const pluginHome = ledgerHome("/work/app", { mode: "plugin", root: "/opt/jorobot" })
const harnessHome = ledgerHome("/work/app", { mode: "standalone", root: "/opt/jorobot" })
const harnessRoot = ledgerHome("/opt/jorobot", { mode: "standalone", root: "/opt/jorobot" })
const override = ledgerHome("/work/app", { mode: "plugin", root: "/opt/jorobot" }, { JOROBOT_HOME: "/tmp/explicit" })
const bare = ledgerHome("/work/app", null)
const charter = idleCharter(
  { python: "/venv/bin/python", root: "/opt/jorobot" },
  "/work/app/.jorobot",
)
const failures = []
if (pluginHome !== "/work/app/.jorobot") failures.push("plugin " + pluginHome)
if (harnessHome !== "/work/app/.jorobot") failures.push("standalone " + harnessHome)
if (harnessRoot !== "/opt/jorobot/data") failures.push("standalone root " + harnessRoot)
if (override !== "/tmp/explicit") failures.push("override " + override)
if (bare !== "/work/app/data") failures.push("bare " + bare)
if (!charter.includes("/venv/bin/python /opt/jorobot/scripts/run_idle_session.py")) {
  failures.push("charter command")
}
if (!charter.includes("JOROBOT_HOME=/work/app/.jorobot")) failures.push("home")
if (!charter.includes("--dry-run when JOROBOT_MODEL is unset")) failures.push("dry-run")
if (failures.length) {
  console.error(failures.join("\\n"))
  process.exit(1)
}
""" % json.dumps(PLUGIN.as_uri())
    completed = subprocess.run(
        [node, "--input-type=module", "-e", script],
        text=True,
        capture_output=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr


def test_detected_hosts_uses_cli_config_and_app_bundles(tmp_path):
    nowhere = lambda _name: None
    assert detected_hosts(tmp_path, which=nowhere, app_dirs=[], data_dirs=[]) == []
    assert choose_mode([]) == "standalone"

    assert detected_hosts(
        tmp_path,
        which=lambda name: "/bin/opencode" if name == "opencode" else None,
        app_dirs=[],
        data_dirs=[],
    ) == ["opencode"]

    chamber = tmp_path / "OpenChamber.app"
    chamber.mkdir()
    assert detected_hosts(tmp_path, which=nowhere, app_dirs=[chamber], data_dirs=[]) == [
        "openchamber"
    ]
    assert choose_mode(["openchamber"]) == "plugin"

    config = tmp_path / "opencode" / "opencode.json"
    config.parent.mkdir()
    config.write_text("{}\n")
    assert detected_hosts(tmp_path, which=nowhere, app_dirs=[], data_dirs=[]) == ["opencode"]
    assert config.read_text() == "{}\n"


def test_auto_installs_the_plugin_when_a_host_is_present(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "jorobot.harness.install.detected_hosts",
        lambda home=None: ["opencode"],
    )
    text = install_auto(ROOT, tmp_path)
    record = json.loads((tmp_path / "jorobot" / "install.json").read_text())
    assert record["mode"] == "plugin"
    assert record["detected"] == ["opencode"]
    assert opencode_plugin_dir(tmp_path).is_symlink()
    assert text.startswith("Found OpenCode. Installing JoroBot as a plugin.")


def test_auto_installs_the_harness_when_nothing_is_installed(tmp_path, monkeypatch):
    monkeypatch.setattr("jorobot.harness.install.detected_hosts", lambda home=None: [])
    monkeypatch.setattr(shutil, "which", lambda _name: "/usr/bin/opencode")
    text = install_auto(ROOT, tmp_path)
    record = json.loads((tmp_path / "jorobot" / "install.json").read_text())
    assert record["mode"] == "standalone"
    assert record["detected"] == []
    assert not opencode_plugin_dir(tmp_path).exists()
    assert "self-contained harness" in text


def test_make_install_options():
    text = (ROOT / "Makefile").read_text()
    assert "install.py auto" in text
    assert "install.py plugin" in text
    assert "install.py standalone" in text
    assert "opencode auth login" in next_steps("plugin", ROOT)
    assert "opencode auth login" in next_steps("standalone", ROOT)
