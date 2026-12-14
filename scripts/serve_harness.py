#!/usr/bin/env python3
"""PatternFly console plus the OpenCode child for this repository.

``make start`` records this process. The console is the address people
open. OpenCode serves the agent on ``JOROBOT_OPENCODE_PORT`` (default:
the console port plus one) and stays in this process group, so the
SIGTERM from ``make stop`` reaches both.
"""

from __future__ import annotations

import os
import secrets
import shutil
import signal
import subprocess
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from jorobot.harness.console import build_server, password_path, write_password  # noqa: E402
from jorobot.harness.server import serve_command  # noqa: E402


def ensure_ui() -> None:
    """Build the PatternFly app when Node is available and ``ui/dist`` is missing."""

    index = ROOT / "ui" / "dist" / "index.html"
    if index.is_file() or shutil.which("npm") is None:
        return
    ui = ROOT / "ui"
    if not (ui / "package.json").is_file():
        return
    subprocess.run(["npm", "install"], cwd=ui, check=False)
    subprocess.run(["npm", "run", "build"], cwd=ui, check=False)


def main() -> int:
    host = os.environ.get("JOROBOT_HOST", "127.0.0.1").strip() or "127.0.0.1"
    port = int(os.environ.get("JOROBOT_PORT", "4747"))
    opencode_port = int(os.environ.get("JOROBOT_OPENCODE_PORT", str(port + 1)))
    password = os.environ.get("OPENCODE_PASSWORD", "").strip() or secrets.token_urlsafe(24)
    os.environ["OPENCODE_PASSWORD"] = password
    try:
        write_password(password_path(), password)
    except OSError as exc:
        print(f"[harness] could not store the OpenCode password: {exc}", flush=True)

    ensure_ui()

    child: subprocess.Popen[bytes] | None = None
    if shutil.which("opencode"):
        try:
            command = serve_command(host, opencode_port)
        except FileNotFoundError:
            command = []
        if command:
            insert_at = command.index("serve") + 1
            command[insert_at:insert_at] = ["--cors", f"http://{host}:{port}"]
            child = subprocess.Popen(
                command,
                cwd=ROOT,
                env=os.environ.copy(),
                stdin=subprocess.DEVNULL,
                start_new_session=False,
            )

    server = build_server(
        host,
        port,
        opencode_url=f"http://{host}:{opencode_port}",
        password=password,
    )

    def stop_children(_signum: int | None = None, _frame: object | None = None) -> None:
        if child is not None and child.poll() is None:
            child.terminate()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, stop_children)
    signal.signal(signal.SIGINT, stop_children)
    try:
        server.serve_forever()
    finally:
        if child is not None and child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
