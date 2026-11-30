"""PatternFly console for the self-contained harness.

``make start`` publishes this process. It serves the built UI in
``ui/dist`` (or a small PatternFly page when that build is absent), the
logo, and a read-only view of the ledger. Coding sessions are proxied
to the OpenCode child so the browser never sees the server password.
"""

from __future__ import annotations

import base64
import json
import mimetypes
import os
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from jorobot.harness.server import ROOT, home_dir

STATIC_DIR = ROOT / "ui" / "dist"
LOGO_PATH = ROOT / "assets" / "jorobot-logo.png"
PASSWORD_NAME = "opencode.password"
MAX_BODY = 1_000_000

# Used when ``ui/dist`` has not been built. Same palette as ``ui/src/theme.css``.
FALLBACK_HTML = """<!doctype html>
<html lang="en" class="pf-v6-theme-dark">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>JoroBot</title>
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/@patternfly/patternfly@6/patternfly.min.css" />
  <style>
    html.pf-v6-theme-dark {
      --pf-t--global--color--brand--default: #ffe14a;
      --pf-t--global--color--brand--hover: #fff176;
      --pf-t--global--text--color--brand--default: #ffe14a;
      --pf-t--global--background--color--primary--default: #000000;
      --pf-t--global--background--color--secondary--default: #1e272d;
      --pf-t--global--border--color--default: #3a454c;
      --pf-t--global--text--color--regular: #d7dde2;
    }
    body, .pf-v6-c-page { background: #000000; color: #d7dde2; }
    .pf-v6-c-masthead { background: #000000; box-shadow: inset 0 -2px 0 #ffe14a; }
    .pf-v6-c-card { background: #242c32; border-top: 2px solid #ffe14a; }
    .jorobot-brand { display: flex; align-items: center; gap: 0.75rem; }
    .jorobot-brand img { height: 72px; }
    .jorobot-kicker { color: #ffe14a; letter-spacing: 0.2em; text-transform: uppercase; font-size: 0.75rem; }
    main { padding: 1.5rem; display: grid; gap: 1rem; }
  </style>
</head>
<body class="pf-v6-c-page">
  <header class="pf-v6-c-masthead">
    <div class="pf-v6-c-masthead__main">
      <a class="jorobot-brand" href="/">
        <img src="/jorobot-logo.png" alt="" />
        <span>
          <strong style="letter-spacing:0.18em">JOROBOT</strong><br />
          <span class="jorobot-kicker">Resilient Intelligence</span>
        </span>
      </a>
    </div>
  </header>
  <main>
    <section class="pf-v6-c-card">
      <div class="pf-v6-c-card__title">Overview</div>
      <div class="pf-v6-c-card__body">
        <p class="jorobot-kicker">Self-contained harness</p>
        <p id="summary">Loading the ledger…</p>
        <p id="runtime"></p>
      </div>
    </section>
    <section class="pf-v6-c-card">
      <div class="pf-v6-c-card__title">Ledger</div>
      <div class="pf-v6-c-card__body" id="ledger"></div>
    </section>
  </main>
  <script>
    async function load() {
      const ledger = await fetch("/api/ledger").then((r) => r.json());
      const runtime = await fetch("/api/runtime").then((r) => r.json());
      document.getElementById("summary").textContent =
        ledger.latest_summary || "No idle evaluation has been recorded yet.";
      document.getElementById("runtime").textContent = runtime.opencode
        ? "OpenCode is connected."
        : "OpenCode is offline. The workspace is available after the agent starts.";
      const lines = [];
      lines.push(ledger.sessions + " sessions, " + ledger.failures + " failures.");
      for (const row of ledger.steering) {
        lines.push((row.active ? "active" : "withdrawn") + " · " + row.model + " · " + row.text);
      }
      for (const row of ledger.edits) {
        lines.push(row.status + " · " + (row.target || row.id));
      }
      const ledgerEl = document.getElementById("ledger");
      ledgerEl.textContent = "";
      if (lines.length === 0) {
        ledgerEl.textContent = "The ledger is empty.";
      }
      for (const line of lines) {
        const row = document.createElement("p");
        row.textContent = line;
        ledgerEl.appendChild(row);
      }
    }
    load().catch((err) => {
      document.getElementById("summary").textContent = String(err);
    });
  </script>
</body>
</html>
"""


def password_path() -> Path:
    return home_dir() / "run" / PASSWORD_NAME


def write_password(path: Path, password: str) -> None:
    """Store the OpenCode basic-auth password where the ledger lives.

    The file is mode 0600. The console reads it to proxy session calls.
    It is not returned by any API.
    """

    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write(password)
        if not password.endswith("\n"):
            handle.write("\n")


def read_password(path: Path | None = None) -> str:
    env = os.environ.get("OPENCODE_PASSWORD", "").strip()
    if env:
        return env
    target = path or password_path()
    try:
        return target.read_text().strip()
    except OSError:
        return ""


def ledger_view(path: Path) -> dict:
    """Counts and the lines the console renders. Vectors stay out of this payload."""

    empty = {
        "sessions": 0,
        "failures": 0,
        "diagnoses": 0,
        "steering": [],
        "edits": [],
        "latest_summary": "",
    }
    if not path.is_file():
        return empty
    try:
        state = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError, UnicodeError):
        return empty
    if not isinstance(state, dict):
        return empty

    steering = []
    for row in state.get("steering") or []:
        if not isinstance(row, dict):
            continue
        steering.append(
            {
                "id": str(row.get("steering_id", "")),
                "model": str(row.get("model", "")),
                "text": str(row.get("text", "")),
                "active": bool(row.get("active")),
            }
        )
    edits = []
    for row in state.get("edits") or []:
        if not isinstance(row, dict):
            continue
        targets = row.get("target_tensors") or []
        target = ""
        if isinstance(targets, list) and targets:
            target = str(targets[0])
        edits.append(
            {
                "id": str(row.get("edit_id", "")),
                "model": str(row.get("model", "")),
                "status": str(row.get("status", "")),
                "target": target,
                "reason": str(row.get("reason", "")),
            }
        )
    diagnoses = state.get("diagnoses") or []
    summary = ""
    if isinstance(diagnoses, list) and diagnoses and isinstance(diagnoses[-1], dict):
        summary = str(diagnoses[-1].get("summary", ""))
    return {
        "sessions": len(state.get("sessions") or []),
        "failures": len(state.get("failures") or []),
        "diagnoses": len(diagnoses) if isinstance(diagnoses, list) else 0,
        "steering": steering,
        "edits": edits,
        "latest_summary": summary,
    }


def resolve_static(root: Path, url_path: str, logo: Path = LOGO_PATH) -> Path | None:
    """A file inside ``root``, the logo, or nothing.

    ``..`` segments cannot escape ``root``. A missing UI build still
    serves the logo from ``assets/``.
    """

    parsed = urllib.parse.urlsplit(url_path)
    raw = urllib.parse.unquote(parsed.path)
    if raw == "/jorobot-logo.png" and logo.is_file():
        return logo
    name = raw.lstrip("/")
    if not name or name.endswith("/"):
        name = "index.html"
    if not root.is_dir():
        return None
    root_resolved = root.resolve()
    candidate = (root_resolved / name).resolve()
    try:
        candidate.relative_to(root_resolved)
    except ValueError:
        return None
    if candidate.is_file():
        return candidate
    return None


def opencode_reachable(url: str, password: str, timeout: float = 1.5) -> bool:
    if not url:
        return False
    request = urllib.request.Request(url)
    if password:
        token = base64.b64encode(f"opencode:{password}".encode()).decode()
        request.add_header("Authorization", f"Basic {token}")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status < 500
    except urllib.error.HTTPError as exc:
        return exc.code < 500
    except (OSError, urllib.error.URLError):
        return False


class ConsoleServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        address: tuple[str, int],
        handler: type[BaseHTTPRequestHandler],
        *,
        opencode_url: str,
        password: str,
        static_dir: Path,
        ledger_path: Path,
        logo_path: Path,
    ) -> None:
        super().__init__(address, handler)
        self.opencode_url = opencode_url.rstrip("/")
        self.password = password
        self.static_dir = static_dir
        self.ledger_path = ledger_path
        self.logo_path = logo_path


class ConsoleHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        return

    def do_GET(self) -> None:
        path = urllib.parse.urlsplit(self.path).path
        if path == "/api/ledger":
            self._json(200, ledger_view(self.server.ledger_path))
            return
        if path == "/api/runtime":
            up = opencode_reachable(self.server.opencode_url, self.server.password)
            self._json(
                200,
                {
                    "opencode": up,
                    "opencode_url": self.server.opencode_url if up else "",
                },
            )
            return
        if path.startswith("/api/opencode"):
            self._proxy("GET")
            return
        self._static()

    def do_POST(self) -> None:
        path = urllib.parse.urlsplit(self.path).path
        if path.startswith("/api/opencode"):
            self._proxy("POST")
            return
        self._json(404, {"error": "not found"})

    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _static(self) -> None:
        target = resolve_static(self.server.static_dir, self.path, self.server.logo_path)
        if target is None:
            path = urllib.parse.urlsplit(self.path).path
            index = self.server.static_dir / "index.html"
            if path.startswith("/api"):
                self._json(404, {"error": "not found"})
                return
            if index.is_file():
                target = index
            else:
                body = FALLBACK_HTML.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
        mime, _ = mimetypes.guess_type(target.name)
        if target.suffix == ".js":
            mime = "text/javascript"
        body = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _proxy(self, method: str) -> None:
        if not self.server.opencode_url:
            self._json(502, {"error": "OpenCode is not configured"})
            return
        parsed = urllib.parse.urlsplit(self.path)
        suffix = parsed.path[len("/api/opencode") :] or "/"
        if not suffix.startswith("/"):
            suffix = "/" + suffix
        target = f"{self.server.opencode_url}/api{suffix}"
        if parsed.query:
            target += "?" + parsed.query
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length > MAX_BODY:
            self._json(413, {"error": "body too large"})
            return
        data = self.rfile.read(length) if length else None
        request = urllib.request.Request(target, data=data, method=method)
        if data is not None:
            request.add_header("Content-Type", self.headers.get("Content-Type", "application/json"))
        if self.server.password:
            token = base64.b64encode(f"opencode:{self.server.password}".encode()).decode()
            request.add_header("Authorization", f"Basic {token}")
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                payload = response.read()
                status = response.status
                content_type = response.headers.get("Content-Type", "application/json")
        except urllib.error.HTTPError as exc:
            payload = exc.read()
            status = exc.code
            content_type = exc.headers.get("Content-Type", "text/plain")
        except (OSError, urllib.error.URLError) as exc:
            self._json(502, {"error": str(exc)})
            return
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def build_server(
    host: str,
    port: int,
    *,
    opencode_url: str = "",
    password: str = "",
    static_dir: Path | None = None,
    ledger_path: Path | None = None,
    logo_path: Path | None = None,
) -> ConsoleServer:
    return ConsoleServer(
        (host, port),
        ConsoleHandler,
        opencode_url=opencode_url,
        password=password,
        static_dir=STATIC_DIR if static_dir is None else static_dir,
        ledger_path=home_dir() / "state.json" if ledger_path is None else ledger_path,
        logo_path=LOGO_PATH if logo_path is None else logo_path,
    )


def serve(
    host: str,
    port: int,
    *,
    opencode_url: str = "",
    password: str = "",
    static_dir: Path | None = None,
    ledger_path: Path | None = None,
) -> ConsoleServer:
    """Bind the console and serve until ``shutdown`` is called from another thread."""

    server = build_server(
        host,
        port,
        opencode_url=opencode_url,
        password=password,
        static_dir=static_dir,
        ledger_path=ledger_path,
    )
    server.serve_forever()
    return server
