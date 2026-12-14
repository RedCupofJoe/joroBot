"""PatternFly console for the self-contained harness.

``make start`` publishes this process. It serves the built UI in
``ui/dist`` (or a small PatternFly page when that build is absent), the
logo, and a read-only view of the ledger. Coding sessions are proxied
to the OpenCode child so the browser never sees the server password.
"""

from __future__ import annotations

import base64
import hmac
import json
import mimetypes
import os
import socket
import ssl
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from jorobot.harness.security import (
    MAX_BODY,
    MAX_RESPONSE,
    REQUEST_TIMEOUT_S,
    SECURITY_HEADERS,
    upstream_is_loopback,
    host_header_ok,
    origin_allowed,
    password_is_private,
    proxy_allowed,
    resolve_console_bind,
)
from jorobot.harness import console_api
from jorobot.harness.server import ROOT, home_dir

STATIC_DIR = ROOT / "ui" / "dist"
LOGO_PATH = ROOT / "assets" / "jorobot-logo.png"
PASSWORD_NAME = "opencode.password"

# Used when ``ui/dist`` has not been built. Same palette as ``ui/src/theme.css``.
FALLBACK_HTML = """<!doctype html>
<html lang="en" class="pf-v6-theme-dark">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>JoroBot</title>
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
        const kind = row.simulated ? "simulated" : (row.active ? "active" : "withdrawn");
        lines.push(kind + " · " + row.model + " · " + row.text);
      }
      for (const row of ledger.edits) {
        const kind = row.simulated ? "simulated" : row.status;
        lines.push(kind + " · " + (row.target || row.id));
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
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write(password)
        if not password.endswith("\n"):
            handle.write("\n")
    if not password_is_private(path):
        path.unlink(missing_ok=True)
        raise OSError("password file is not private")


def read_password(path: Path | None = None) -> str:
    env = os.environ.get("OPENCODE_PASSWORD", "").strip()
    if env:
        return env
    target = path or password_path()
    try:
        if not password_is_private(target):
            return ""
        return target.read_text().strip()
    except OSError:
        return ""


def _row_simulated(row: dict, force: bool = False) -> bool:
    if force or row.get("simulated") is True:
        return True
    model = str(row.get("model") or "")
    return model == "fake" or model.startswith("simulation:")


def ledger_view(path: Path) -> dict:
    """Counts and the lines the console renders. Vectors stay out of this payload.

    Rows from ``simulation/state.json`` are included and marked simulated.
    They do not add to the production session count or the diagnosis summary.
    """

    view = _ledger_file(path, force=False)
    if path.name != "state.json":
        return view
    sim = path.parent / "simulation" / "state.json"
    try:
        if sim.is_file() and sim.resolve() != path.resolve():
            extra = _ledger_file(sim, force=True)
            view["steering"].extend(extra["steering"])
            view["edits"].extend(extra["edits"])
            view["simulated_sessions"] = extra["sessions"]
    except OSError:
        return view
    return view


def _ledger_file(path: Path, *, force: bool) -> dict:
    empty = {
        "sessions": 0,
        "failures": 0,
        "diagnoses": 0,
        "steering": [],
        "edits": [],
        "latest_summary": "",
        "simulated_sessions": 0,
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
                "simulated": _row_simulated(row, force),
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
                "simulated": _row_simulated(row, force),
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
        "simulated_sessions": 0,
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


class _RefuseRedirect(urllib.request.HTTPRedirectHandler):
    """A 3xx stays on the console. Credentials are not sent to the next hop."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        return None


def opencode_reachable(url: str, password: str, timeout: float = 1.5) -> bool:
    if not url or not upstream_is_loopback(url):
        return False
    request = urllib.request.Request(url)
    if password:
        token = base64.b64encode(f"opencode:{password}".encode()).decode()
        request.add_header("Authorization", f"Basic {token}")
    opener = urllib.request.build_opener(_RefuseRedirect)
    try:
        with opener.open(request, timeout=timeout) as response:
            return response.status < 500
    except urllib.error.HTTPError as exc:
        return 300 <= exc.code < 500
    except (OSError, urllib.error.URLError):
        return False


class ConsoleServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    max_inflight = 8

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
        bind,
    ) -> None:
        super().__init__(address, handler)
        self.opencode_url = opencode_url.rstrip("/")
        self.password = password
        self.static_dir = static_dir
        self.ledger_path = ledger_path
        self.logo_path = logo_path
        self.bind = bind
        self._slots = threading.BoundedSemaphore(self.max_inflight)

    def process_request(self, request, client_address):  # noqa: ANN001
        if not self._slots.acquire(blocking=False):
            try:
                request.sendall(
                    b"HTTP/1.1 503 Service Unavailable\r\n"
                    b"Content-Length: 0\r\n"
                    b"Connection: close\r\n\r\n"
                )
            except OSError:
                pass
            request.close()
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):  # noqa: ANN001
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()


class ConsoleHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        return

    def handle_one_request(self) -> None:
        self.connection.settimeout(REQUEST_TIMEOUT_S)
        try:
            super().handle_one_request()
        except (TimeoutError, socket.timeout):
            self.close_connection = True

    def do_GET(self) -> None:
        if not self._authorized("GET"):
            return
        path = urllib.parse.urlsplit(self.path).path
        if path == "/api/ledger":
            self._json(200, ledger_view(self.server.ledger_path))
            return
        if path == "/api/overview":
            self._json(200, console_api.overview(self._home()))
            return
        if path == "/api/memory":
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            self._json(
                200,
                console_api.memory_page(
                    self._home(),
                    _first(query, "q"),
                    _first(query, "class"),
                    _limit_query(query),
                ),
            )
            return
        if path == "/api/experiments":
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            self._json(200, console_api.experiments(self._home(), _limit_query(query)))
            return
        if path == "/api/adapters":
            self._json(200, console_api.adapters(self._home()))
            return
        if path == "/api/history":
            self._json(200, console_api.history(self._home()))
            return
        if path == "/api/resources":
            self._json(200, console_api.resources(self._home()))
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
        if not self._authorized("POST"):
            return
        path = urllib.parse.urlsplit(self.path).path
        if path.startswith("/api/opencode"):
            self._proxy("POST")
            return
        try:
            payload = self._read_body()
        except ValueError:
            self._json(400, {"error": "rejected"})
            return
        home = self._home()
        try:
            if path == "/api/memory/delete":
                self._json(200, {"deleted": console_api.delete_memory_row(home, str(payload.get("id") or ""))})
                return
            if path == "/api/memory/export":
                self._json(200, console_api.memory_export(home))
                return
            if path == "/api/experiments/decide":
                self._json(
                    200,
                    console_api.decide_experiment(home, str(payload.get("id") or ""), str(payload.get("decision") or "")),
                )
                return
            if path == "/api/experiments/cancel":
                self._json(200, console_api.cancel_experiments(home))
                return
            if path == "/api/adapters/rollback":
                self._json(200, console_api.rollback_adapter(home, str(payload.get("model") or "")))
                return
            if path == "/api/resources":
                self._json(200, console_api.update_resources(home, payload))
                return
            if path == "/api/workspace/private":
                self._json(200, console_api.mark_private(home, str(payload.get("id") or "")))
                return
        except ValueError as exc:
            self._json(409, {"error": str(exc)[:180]})
            return
        self._json(404, {"error": "not found"})

    def do_PUT(self) -> None:
        self._json(405, {"error": "rejected"})

    def do_PATCH(self) -> None:
        self._json(405, {"error": "rejected"})

    def do_DELETE(self) -> None:
        self._json(405, {"error": "rejected"})

    def _home(self) -> Path:
        return self.server.ledger_path.parent

    def _read_body(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length", "0") or 0)
        except ValueError as exc:
            raise ValueError("rejected") from exc
        if length > MAX_BODY:
            raise ValueError("rejected")
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode())
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise ValueError("rejected") from exc
        if not isinstance(payload, dict):
            raise ValueError("rejected")
        return payload

    def _authorized(self, method: str) -> bool:
        if not host_header_ok(self.headers.get("Host", ""), self.server.bind.host):
            self._json(400, {"error": "rejected"})
            return False
        if self.server.bind.remote and not self._token_ok():
            self._json(401, {"error": "rejected"})
            return False
        if method in {"POST", "PUT", "PATCH", "DELETE"}:
            port = int(self.server.server_address[1])
            if not origin_allowed(self.headers.get("Origin", ""), self.server.bind.host, port):
                self._json(403, {"error": "rejected"})
                return False
        return True

    def _token_ok(self) -> bool:
        expected = self.server.bind.token
        presented = self.headers.get("X-Jorobot-Token", "")
        auth = self.headers.get("Authorization", "")
        if auth.lower().startswith("bearer "):
            presented = auth.split(" ", 1)[1].strip()
        if not expected or not presented:
            return False
        return hmac.compare_digest(presented, expected)

    def _json(self, status: int, payload: dict) -> None:
        self._send(status, json.dumps(payload).encode(), "application/json; charset=utf-8")

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        if len(body) > MAX_RESPONSE:
            body = b'{"error":"response too large"}'
            status = 500
            content_type = "application/json; charset=utf-8"
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for key, value in SECURITY_HEADERS:
            self.send_header(key, value)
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
                self._send(200, FALLBACK_HTML.encode(), "text/html; charset=utf-8")
                return
        mime, _ = mimetypes.guess_type(target.name)
        if target.suffix == ".js":
            mime = "text/javascript"
        body = target.read_bytes()
        if len(body) > 8_000_000:
            self._json(500, {"error": "response too large"})
            return
        self._send(200, body, mime or "application/octet-stream")

    def _proxy(self, method: str) -> None:
        if not self.server.opencode_url or not upstream_is_loopback(self.server.opencode_url):
            self._json(502, {"error": "upstream unavailable"})
            return
        parsed = urllib.parse.urlsplit(self.path)
        suffix = parsed.path[len("/api/opencode") :] or "/"
        if not proxy_allowed(method, suffix, parsed.query):
            self._json(403, {"error": "rejected"})
            return
        target = f"{self.server.opencode_url}/api{suffix}"
        if parsed.query:
            target += "?" + parsed.query
        try:
            length = int(self.headers.get("Content-Length", "0") or 0)
        except ValueError:
            self._json(400, {"error": "rejected"})
            return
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
        opener = urllib.request.build_opener(_RefuseRedirect)
        try:
            with opener.open(request, timeout=REQUEST_TIMEOUT_S) as response:
                payload = response.read(MAX_RESPONSE + 1)
                status = response.status
                content_type = response.headers.get("Content-Type", "application/json")
        except urllib.error.HTTPError as exc:
            if 300 <= exc.code < 400:
                self._json(502, {"error": "upstream redirect refused"})
                return
            payload = exc.read(MAX_RESPONSE + 1)
            status = exc.code
            content_type = exc.headers.get("Content-Type", "text/plain")
        except (OSError, urllib.error.URLError):
            self._json(502, {"error": "upstream unavailable"})
            return
        if len(payload) > MAX_RESPONSE:
            self._json(502, {"error": "response too large"})
            return
        self._send(status, payload, content_type)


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
    decision = resolve_console_bind(host)
    server = ConsoleServer(
        (decision.host, port),
        ConsoleHandler,
        opencode_url=opencode_url,
        password=password,
        static_dir=STATIC_DIR if static_dir is None else static_dir,
        ledger_path=home_dir() / "state.json" if ledger_path is None else ledger_path,
        logo_path=LOGO_PATH if logo_path is None else logo_path,
        bind=decision,
    )
    if decision.remote:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(
            os.environ["JOROBOT_TLS_CERT"],
            os.environ["JOROBOT_TLS_KEY"],
        )
        server.socket = context.wrap_socket(server.socket, server_side=True)
    return server


def _first(query: dict, name: str) -> str:
    values = query.get(name) or [""]
    return str(values[0] or "")


def _limit_query(query: dict) -> int:
    try:
        return int(_first(query, "limit") or "20")
    except ValueError:
        return 20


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
