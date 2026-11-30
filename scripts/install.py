#!/usr/bin/env python3
"""Install JoroBot as an OpenCode/OpenChamber plugin or as this harness.

``make install-plugin`` and ``make install-standalone`` call this script.
Provider accounts stay in OpenCode (``opencode auth login``, then ``/models``).
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jorobot.harness.install import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
