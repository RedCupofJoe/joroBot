"""Isolated execution of candidate code.

Production grading uses rootless Podman. The container has no network, a
read-only work directory, no extra capabilities, and a non-root user. The
image is never pulled. If Podman or the image is missing, grading stops.
It does not run the candidate as a host subprocess.

``FakeSandboxExecutor`` is the deterministic stand-in for unit tests and
the fake backend. Callers select it explicitly. It is not a fallback when
Podman fails.
"""

from __future__ import annotations

import json
import os
import secrets
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path

MAX_OUTPUT = 65_536
ALLOWED_MODULES = frozenset({"re", "math"})


class SandboxUnavailable(RuntimeError):
    """The approved executor cannot run. Host execution is not a substitute."""


class SandboxResultError(RuntimeError):
    """The executor returned an empty, short, or malformed result document."""


@dataclass
class SandboxResult:
    returncode: int
    stdout: str
    stderr: str


def validate_results(stdout: str, expected_tests: int) -> list[dict]:
    """Accept one complete result object and nothing else.

    ``expected_tests`` is the task's case count. A short list, an extra
    list, a missing ``ok`` flag, or an empty document is rejected.
    """

    if expected_tests <= 0:
        raise SandboxResultError("task has no tests")
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise SandboxResultError("malformed sandbox result") from exc
    if not isinstance(payload, dict):
        raise SandboxResultError("malformed sandbox result")
    results = payload.get("results")
    if not isinstance(results, list) or len(results) != expected_tests:
        raise SandboxResultError("incomplete sandbox result")
    for row in results:
        if not isinstance(row, dict):
            raise SandboxResultError("malformed sandbox result")
        if not isinstance(row.get("ok"), bool) or "expr" not in row or "got" not in row:
            raise SandboxResultError("malformed sandbox result")
    return results


def podman_argv(workdir: Path, image: str, name: str) -> list[str]:
    """The container command. No socket mount, no host network, no image pull."""

    work = str(workdir.resolve())
    return [
        "podman",
        "run",
        "--rm",
        "--name",
        name,
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user",
        "65534:65534",
        "--memory=256m",
        "--cpus=1",
        "--pids-limit=64",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=64m",
        "--mount",
        f"type=bind,src={work},destination=/work,ro",
        "--workdir",
        "/work",
        image,
        "python",
        "runner.py",
    ]


def _podman_env() -> dict[str, str]:
    """Client environment for rootless Podman. Secrets stay out."""

    kept: dict[str, str] = {}
    for key in ("PATH", "HOME", "XDG_RUNTIME_DIR", "USER"):
        value = os.environ.get(key)
        if value:
            kept[key] = value
    return kept


class FakeSandboxExecutor:
    """Run the runner protocol in-process with a tiny builtin set.

    Used for the fake backend and for tests. Production callers do not
    select this class.
    """

    def run(self, workdir: Path, timeout_s: float, *, expected_tests: int) -> SandboxResult:
        code = (workdir / "candidate.py").read_text()
        tests = json.loads((workdir / "tests.json").read_text())
        if not isinstance(tests, list) or len(tests) != expected_tests:
            raise SandboxResultError("incomplete sandbox result")
        box: dict[str, SandboxResult | None] = {"result": None}

        def _go() -> None:
            try:
                box["result"] = _execute(code, tests)
            except Exception as exc:  # noqa: BLE001 - the grade is the crash
                box["result"] = SandboxResult(1, "", f"{type(exc).__name__}: {exc}")

        thread = threading.Thread(target=_go, daemon=True)
        thread.start()
        thread.join(timeout_s)
        if thread.is_alive():
            return SandboxResult(1, "", f"execution exceeded {timeout_s}s")
        result = box["result"]
        if result is None:
            raise SandboxResultError("empty sandbox result")
        if result.returncode == 0:
            validate_results(result.stdout, expected_tests)
        return result


class PodmanSandboxExecutor:
    """Rootless Podman. Refuses to pull an image or to run on the host."""

    def __init__(self, image: str | None = None) -> None:
        self.image = image or os.environ.get("JOROBOT_SANDBOX_IMAGE", "jorobot-sandbox:local")

    def run(self, workdir: Path, timeout_s: float, *, expected_tests: int) -> SandboxResult:
        if not _podman_binary():
            raise SandboxUnavailable("podman is not installed")
        if not _image_present(self.image):
            raise SandboxUnavailable(f"sandbox image {self.image} is not present")
        name = f"jorobot-grade-{secrets.token_hex(4)}"
        command = podman_argv(workdir, self.image, name)
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=timeout_s,
                env=_podman_env(),
                check=False,
            )
        except subprocess.TimeoutExpired:
            subprocess.run(
                ["podman", "rm", "-f", name],
                capture_output=True,
                text=True,
                timeout=15,
                env=_podman_env(),
                check=False,
            )
            return SandboxResult(1, "", f"execution exceeded {timeout_s}s")
        stdout = (completed.stdout or "")[:MAX_OUTPUT]
        stderr = (completed.stderr or "")[:MAX_OUTPUT]
        if completed.returncode != 0:
            return SandboxResult(completed.returncode, stdout, stderr)
        validate_results(stdout, expected_tests)
        return SandboxResult(0, stdout, stderr)


def default_executor() -> FakeSandboxExecutor | PodmanSandboxExecutor:
    """``JOROBOT_SANDBOX=fake`` selects the test executor. The default is Podman."""

    choice = (os.environ.get("JOROBOT_SANDBOX", "podman") or "podman").strip().lower()
    if choice == "fake":
        return FakeSandboxExecutor()
    if choice == "podman":
        return PodmanSandboxExecutor()
    raise SandboxUnavailable(f"unknown sandbox {choice}")


def _podman_binary() -> bool:
    return subprocess.run(
        ["podman", "version"],
        capture_output=True,
        text=True,
        timeout=10,
        env=_podman_env(),
        check=False,
    ).returncode == 0


def _image_present(image: str) -> bool:
    completed = subprocess.run(
        ["podman", "image", "exists", image],
        capture_output=True,
        text=True,
        timeout=10,
        env=_podman_env(),
        check=False,
    )
    return completed.returncode == 0


def _restricted_import(name: str, globals=None, locals=None, fromlist=(), level: int = 0):
    if level != 0 or name not in ALLOWED_MODULES:
        raise ModuleNotFoundError(name)
    return __import__(name, globals, locals, fromlist, level)


def _builtins() -> dict:
    return {
        "abs": abs,
        "all": all,
        "any": any,
        "bool": bool,
        "dict": dict,
        "enumerate": enumerate,
        "float": float,
        "int": int,
        "len": len,
        "list": list,
        "max": max,
        "min": min,
        "range": range,
        "repr": repr,
        "reversed": reversed,
        "set": set,
        "sorted": sorted,
        "str": str,
        "sum": sum,
        "tuple": tuple,
        "zip": zip,
        "Exception": Exception,
        "True": True,
        "False": False,
        "None": None,
        "__import__": _restricted_import,
    }


def _execute(code: str, tests: list) -> SandboxResult:
    namespace = {"__builtins__": _builtins()}
    exec(compile(code, "candidate.py", "exec"), namespace, namespace)  # noqa: S102
    results = []
    for case in tests:
        try:
            got = eval(case["expr"], {"__builtins__": _builtins()}, namespace)  # noqa: S307
            ok = repr(got) == case["expected_repr"]
        except Exception as exc:  # noqa: BLE001 - one case, not the process
            got = f"{type(exc).__name__}: {exc}"
            ok = False
        results.append({"expr": case["expr"], "ok": ok, "got": str(got)})
    return SandboxResult(0, json.dumps({"results": results}), "")
