"""Request-scoped activation hooks.

The hook adds a reversible shift along a direction and removes itself when
the request scope closes, including when the request raises.
"""

from __future__ import annotations

from types import TracebackType

import numpy as np


class HookSession:
    """A stack of removers. ``close`` runs all of them."""

    def __init__(self) -> None:
        self._removers: list = []
        self.closed = False

    def add(self, remover) -> None:
        if self.closed:
            raise RuntimeError("hook session is closed")
        self._removers.append(remover)

    def close(self) -> None:
        self.closed = True
        while self._removers:
            remover = self._removers.pop()
            remover()

    def __enter__(self) -> "HookSession":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()


class _RecordingModule:
    """Stand-in used when a real module is not required for the test."""

    def __init__(self) -> None:
        self.hooks: list = []

    def register_forward_hook(self, fn):
        self.hooks.append(fn)

        def remove() -> None:
            if fn in self.hooks:
                self.hooks.remove(fn)

        return remove

    def forward(self, hidden: np.ndarray) -> np.ndarray:
        value = hidden
        for hook in list(self.hooks):
            value = hook(self, value)
        return value


def steer_activation(module, vector: np.ndarray, alpha: float, session: HookSession):
    """Subtract ``alpha`` times the projection onto ``vector`` for one request."""

    direction = np.asarray(vector, dtype=np.float64).reshape(-1)
    norm = float(np.linalg.norm(direction))
    if norm == 0.0 or not np.isfinite(norm):
        raise ValueError("activation direction must be finite and nonzero")
    unit = direction / norm

    def hook(_module, hidden: np.ndarray) -> np.ndarray:
        array = np.asarray(hidden, dtype=np.float64)
        projected = array @ unit
        return array - float(alpha) * np.outer(projected, unit)

    remover = module.register_forward_hook(hook)
    session.add(remover)
    return remover
