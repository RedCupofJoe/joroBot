"""Console bind policy, proxy allow-list, and password-file checks.

Loopback is the default. A non-loopback bind is refused unless the
operator set ``JOROBOT_ALLOW_REMOTE=1``, supplied ``JOROBOT_CONSOLE_TOKEN``,
and pointed ``JOROBOT_TLS_CERT`` and ``JOROBOT_TLS_KEY`` at existing files.
The OpenCode child is always loopback, separate from the console bind.
"""

from __future__ import annotations

import ipaddress
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlsplit

MAX_BODY = 1_000_000
MAX_RESPONSE = 1_048_576
REQUEST_TIMEOUT_S = 20
MAX_INFLIGHT = 8
OPENCODE_BIND = "127.0.0.1"

CSP = (
    "default-src 'self'; "
    "img-src 'self' data:; "
    "style-src 'self' 'unsafe-inline'; "
    "script-src 'self' 'unsafe-inline'; "
    "connect-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'none'; "
    "form-action 'self'"
)

SECURITY_HEADERS = (
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "no-referrer"),
    ("X-Frame-Options", "DENY"),
    ("Content-Security-Policy", CSP),
    ("Cache-Control", "no-store"),
)

_SESSION_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
_LIMIT = re.compile(r"^limit=\d{1,4}$")


@dataclass(frozen=True)
class BindDecision:
    host: str
    remote: bool
    token: str


def is_loopback(host: str) -> bool:
    name = (host or "").strip().lower()
    if name in {"localhost", "127.0.0.1", "::1"}:
        return True
    try:
        return ipaddress.ip_address(name).is_loopback
    except ValueError:
        return False


def resolve_console_bind(host: str) -> BindDecision:
    """Accept loopback, or a remote bind that has a token and TLS files."""

    cleaned = (host or "").strip() or "127.0.0.1"
    if is_loopback(cleaned):
        return BindDecision(cleaned, False, "")
    if os.environ.get("JOROBOT_ALLOW_REMOTE", "").strip() != "1":
        raise ValueError("refusing non-loopback bind")
    token = os.environ.get("JOROBOT_CONSOLE_TOKEN", "").strip()
    cert = os.environ.get("JOROBOT_TLS_CERT", "").strip()
    key = os.environ.get("JOROBOT_TLS_KEY", "").strip()
    if not token or not cert or not key:
        raise ValueError("refusing non-loopback bind")
    if not Path(cert).is_file() or not Path(key).is_file():
        raise ValueError("refusing non-loopback bind")
    return BindDecision(cleaned, True, token)


def password_is_private(path: Path) -> bool:
    """True when ``path`` is a regular file with no group or other bits."""

    try:
        mode = path.stat().st_mode
    except OSError:
        return False
    return stat.S_ISREG(mode) and (mode & 0o077) == 0


def host_header_ok(header: str, bind_host: str) -> bool:
    if not header:
        return False
    hostname = header.rsplit(":", 1)[0].strip("[]").lower()
    if is_loopback(bind_host):
        return is_loopback(hostname)
    return hostname == bind_host.strip().lower()


def origin_allowed(origin: str, bind_host: str, port: int) -> bool:
    """State-changing browser calls must come from this console."""

    if not origin or origin == "null":
        return False
    parsed = urlsplit(origin)
    if parsed.scheme not in {"http", "https"} or parsed.path not in {"", "/"}:
        return False
    if parsed.query or parsed.fragment:
        return False
    try:
        origin_port = parsed.port
    except ValueError:
        return False
    if origin_port != port:
        return False
    host = parsed.hostname or ""
    if is_loopback(bind_host):
        return is_loopback(host)
    return host.lower() == bind_host.strip().lower()


def normalize_proxy_path(raw: str) -> str | None:
    """Decode and reject traversal. Returns the OpenCode path suffix."""

    decoded = unquote(raw or "")
    if "\\" in decoded or "\x00" in decoded or "//" in decoded:
        return None
    if not decoded.startswith("/"):
        decoded = "/" + decoded
    parts: list[str] = []
    for part in decoded.split("/"):
        if part in {"", "."}:
            continue
        if part == "..":
            return None
        parts.append(part)
    return "/" + "/".join(parts)


def proxy_allowed(method: str, suffix: str, query: str) -> bool:
    """Methods and paths the PatternFly workspace actually calls."""

    path = normalize_proxy_path(suffix)
    if path is None:
        return False
    if method == "GET" and path == "/session":
        return query == "" or _LIMIT.fullmatch(query) is not None
    if method == "POST" and path == "/session":
        return query == ""
    session, _, rest = path.removeprefix("/session/").partition("/")
    if not path.startswith("/session/") or not _SESSION_ID.fullmatch(session):
        return False
    if method == "GET" and rest == "message" and query == "":
        return True
    if method == "POST" and rest == "prompt" and query == "":
        return True
    return False


def upstream_is_loopback(url: str) -> bool:
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"}:
        return False
    return is_loopback(parsed.hostname or "")
