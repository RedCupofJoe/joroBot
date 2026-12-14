"""The test suite grades with the fake executor.

Production grading uses Podman. Tests opt into the fake executor here so
the suite does not need a container image and does not run candidate code
as a host subprocess.
"""

import os

os.environ.setdefault("JOROBOT_SANDBOX", "fake")
