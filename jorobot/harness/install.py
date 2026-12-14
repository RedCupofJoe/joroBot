"""Install JoroBot as an OpenCode/OpenChamber plugin or as this harness.

Two modes, one provider setup:

* ``plugin`` — for someone who already runs OpenCode or OpenChamber.
  The Python ledger runtime is installed in this repository. A symlink is
  added at ``<config>/opencode/plugins/jorobot``, which OpenCode discovers
  on its own. OpenChamber loads the same code when the user adds the
  ``openchamber/`` folder under Settings → Extensions. This module never
  reads or writes ``opencode.json``: provider keys stay where ``opencode
  auth login`` put them.
* ``standalone`` — this repository is the coding harness. ``make start``
  serves the PatternFly console. OpenCode runs beside it, with the project
  plugin linked from ``.opencode``. Provider login is still OpenCode's.

``JOROBOT_CONFIG_HOME`` overrides the parent of the ``opencode`` and
``jorobot`` config directories (default ``$XDG_CONFIG_HOME`` or
``~/.config``). Tests point it at a temporary directory.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
import uuid
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLUGIN_LINK_NAME = "jorobot"


class InstallError(Exception):
    """A step the user has to fix before the install can finish."""


def config_home() -> Path:
    override = os.environ.get("JOROBOT_CONFIG_HOME", "").strip()
    if override:
        return Path(override).expanduser()
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    base = Path(xdg).expanduser() if xdg else Path.home() / ".config"
    return base


def plugin_source(root: Path = ROOT) -> Path:
    """Directory OpenCode and OpenChamber both load. ``index.js`` lives here."""

    return (root / "openchamber" / "plugin").resolve()


def python_bin(root: Path = ROOT) -> Path:
    return root / ".venv" / "bin" / "python"


def install_record_path(home: Path | None = None) -> Path:
    return (home or config_home()) / "jorobot" / "install.json"


def opencode_plugin_dir(home: Path | None = None) -> Path:
    return (home or config_home()) / "opencode" / "plugins" / PLUGIN_LINK_NAME


def _app_dirs() -> list[Path]:
    """Desktop app bundles. Existence is the signal; contents are not read."""

    roots = [Path("/Applications"), Path.home() / "Applications"]
    local = os.environ.get("LOCALAPPDATA", "").strip()
    if local:
        roots.append(Path(local) / "Programs")
    names = ("OpenCode.app", "OpenChamber.app")
    return [root / name for root in roots for name in names]


def _openchamber_data_dirs() -> list[Path]:
    home = Path.home()
    return [
        home / "Library" / "Application Support" / "OpenChamber",
        home / ".local" / "share" / "openchamber",
    ]


def _opencode_configured(home: Path) -> bool:
    directory = home / "opencode"
    return any(
        (directory / name).is_file()
        for name in ("opencode.json", "opencode.jsonc", "service.json")
    )


def detected_hosts(
    home: Path | None = None,
    *,
    which: Callable[[str], str | None] | None = None,
    app_dirs: list[Path] | None = None,
    data_dirs: list[Path] | None = None,
) -> list[str]:
    """Which of OpenCode and OpenChamber are already on this machine.

    A hit is the CLI on ``PATH``, an OpenCode config file, or an app
    bundle / OpenChamber data directory. Config files are only tested
    for existence. Their contents, including provider keys, are not read.
    """

    finder = which or shutil.which
    base = home if home is not None else config_home()
    apps = _app_dirs() if app_dirs is None else app_dirs
    datas = _openchamber_data_dirs() if data_dirs is None else data_dirs
    found: list[str] = []
    opencode_app = any(path.name == "OpenCode.app" and path.exists() for path in apps)
    if finder("opencode") or _opencode_configured(base) or opencode_app:
        found.append("opencode")
    openchamber_app = any(path.name == "OpenChamber.app" and path.exists() for path in apps)
    openchamber_data = any(path.exists() for path in datas)
    if finder("openchamber") or openchamber_app or openchamber_data:
        found.append("openchamber")
    return found


def choose_mode(hosts: list[str]) -> str:
    """Plugin when OpenCode or OpenChamber is present, otherwise the harness."""

    return "plugin" if hosts else "standalone"


def detection_summary(hosts: list[str]) -> str:
    if not hosts:
        return (
            "OpenCode and OpenChamber are not installed. "
            "Installing the self-contained harness."
        )
    names = " and ".join("OpenCode" if host == "opencode" else "OpenChamber" for host in hosts)
    return f"Found {names}. Installing JoroBot as a plugin."


def _require_runtime(root: Path) -> Path:
    binary = python_bin(root)
    script = root / "scripts" / "run_idle_session.py"
    if not binary.is_file() or not script.is_file():
        raise InstallError(
            "The Python harness is not installed in this repository yet. "
            "Run make install-plugin or make install-standalone from the repo."
        )
    source = plugin_source(root)
    if not (source / "index.js").is_file():
        raise InstallError(f"OpenCode plugin is missing at {source / 'index.js'}")
    return binary


def write_record(mode: str, root: Path = ROOT, home: Path | None = None) -> Path:
    """Remember where the idle loop's interpreter and plugin live.

    The plugin reads this file to find the venv when the chat is happening
    in some other project. ``mode`` is ``plugin`` or ``standalone``.
    """

    binary = _require_runtime(root)
    path = install_record_path(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "installation_id": uuid.uuid4().hex,
        "mode": mode,
        "root": str(root.resolve()),
        "python": str(binary.resolve()),
        "plugin": str(plugin_source(root)),
        "installed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    path.write_text(json.dumps(payload, indent=2) + "\n")
    return path


def link_global_plugin(root: Path = ROOT, home: Path | None = None) -> Path:
    """Point OpenCode's global plugin directory at this repo.

    A real directory at the destination is left untouched: it may be a
    plugin the user installed by hand. An existing symlink is replaced
    when it already points here, and replaced when it points somewhere
    else only if its last path component is ``jorobot`` and it is a link.
    """

    source = plugin_source(root)
    _require_runtime(root)
    dest = opencode_plugin_dir(home)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_symlink():
        current = dest.resolve()
        if current == source:
            return dest
        dest.unlink()
    elif dest.exists():
        raise InstallError(
            f"{dest} already exists and is not a symlink. "
            "Move that plugin aside, then rerun make install-plugin."
        )
    dest.symlink_to(source, target_is_directory=True)
    return dest


def unlink_global_plugin(root: Path = ROOT, home: Path | None = None) -> bool:
    """Remove the global symlink when it points at this repository.

    Returns true when a link was removed. A directory, or a link to some
    other plugin, is left in place and reported as an error.
    """

    dest = opencode_plugin_dir(home)
    if not dest.exists() and not dest.is_symlink():
        return False
    if not dest.is_symlink():
        raise InstallError(f"{dest} is not the JoroBot symlink; left it in place.")
    if dest.resolve() != plugin_source(root):
        raise InstallError(f"{dest} points at a different plugin; left it in place.")
    dest.unlink()
    return True


def next_steps(mode: str, root: Path = ROOT, link: Path | None = None) -> str:
    """The configuration that remains is OpenCode's, in both modes."""

    auth = (
        "Connect a provider the same way you would for OpenCode:\n"
        "  opencode auth login\n"
        "In the OpenCode or OpenChamber chat the same step is /connect, "
        "then /models to choose a model.\n"
        "Project and global model defaults live in opencode.jsonc "
        "(https://opencode.ai/docs/config). JoroBot does not keep a second login."
    )
    if mode == "plugin":
        where = str(link) if link is not None else str(opencode_plugin_dir())
        return (
            "JoroBot is registered as an OpenCode plugin.\n"
            f"  {where}\n"
            "Restart OpenCode if it is already running.\n"
            "\n"
            "OpenChamber: Settings → Extensions → Add, and paste this folder:\n"
            f"  {root.resolve() / 'openchamber'}\n"
            "Approve “Add a plugin to OpenCode”. OpenChamber loads the plugin "
            "into the OpenCode it runs. That approval does not write your "
            "opencode.json.\n"
            "\n"
            + auth
            + "\n\n"
            "Idle learning for each project is stored in that project's .jorobot/ "
            "directory. Set JOROBOT_MODEL only when an evaluation should use a "
            "different backend than the model you already chose "
            "(local:<hf-id> or an API model id)."
        )
    return (
        "This repository is the JoroBot coding harness.\n"
        "  make start    PatternFly console at http://127.0.0.1:4747\n"
        "  make stop     idle evaluation, then shut that server down\n"
        "\n"
        "The console uses the JoroBot logo palette. OpenCode, the coding agent, "
        "listens on the next port and the console proxies it. OpenChamber can "
        "attach to that OpenCode port from Settings → General → OpenCode Server.\n"
        "\n"
        + auth
        + "\n\n"
        "The harness ledger stays in data/. Set JOROBOT_MODEL when a shutdown "
        "evaluation should use a local or API backend; unset uses the fake backend."
    )


def opencode_missing_message() -> str:
    return (
        "The OpenCode CLI is not on PATH. Install OpenCode v2, then rerun "
        "make install-standalone:\n"
        "  brew install anomalyco/tap/opencode-v2\n"
        "  curl -fsSL https://opencode.ai/v2/install | bash\n"
        "https://opencode.ai/docs"
    )


def install_auto(root: Path = ROOT, home: Path | None = None) -> str:
    """Pick plugin or standalone from what is already installed."""

    hosts = detected_hosts(home)
    mode = choose_mode(hosts)
    summary = detection_summary(hosts)
    try:
        if mode == "plugin":
            body = install_plugin(root, home)
        else:
            body = install_standalone(root, home)
    except InstallError as exc:
        _record_detected(home, hosts)
        raise InstallError(f"{summary}\n\n{exc}") from exc
    _record_detected(home, hosts)
    return summary + "\n\n" + body


def _record_detected(home: Path | None, hosts: list[str]) -> None:
    record = install_record_path(home)
    try:
        payload = json.loads(record.read_text())
    except (OSError, json.JSONDecodeError):
        return
    if isinstance(payload, dict):
        payload["detected"] = hosts
        record.write_text(json.dumps(payload, indent=2) + "\n")


def install_plugin(root: Path = ROOT, home: Path | None = None) -> str:
    link = link_global_plugin(root, home)
    write_record("plugin", root, home)
    return next_steps("plugin", root, link)


def install_standalone(root: Path = ROOT, home: Path | None = None) -> str:
    write_record("standalone", root, home)
    text = next_steps("standalone", root)
    if shutil.which("opencode") is None:
        raise InstallError(text + "\n\n" + opencode_missing_message())
    return text


def uninstall_plugin(root: Path = ROOT, home: Path | None = None) -> str:
    removed = unlink_global_plugin(root, home)
    record = install_record_path(home)
    cleared = False
    if record.is_file():
        try:
            mode = json.loads(record.read_text()).get("mode")
        except (OSError, json.JSONDecodeError):
            mode = None
        if mode == "plugin":
            record.unlink()
            cleared = True
    if not removed and not cleared:
        return "No JoroBot OpenCode plugin link was installed."
    return "Removed the JoroBot plugin from OpenCode. Provider settings were left as they are."


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode",
        choices=("auto", "plugin", "standalone", "uninstall-plugin"),
    )
    args = parser.parse_args(argv)
    try:
        if args.mode == "auto":
            text = install_auto()
        elif args.mode == "plugin":
            text = install_plugin()
        elif args.mode == "standalone":
            text = install_standalone()
        else:
            text = uninstall_plugin()
    except InstallError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
