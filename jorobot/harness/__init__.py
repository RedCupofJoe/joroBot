"""The boundary between OpenChamber and the ledger.

``opencode.harvest`` reads plugin snapshots in ``data/transcripts``.
``capture`` records the practice-task session the idle loop runs itself.
``server`` starts and stops the harness. ``console`` is the PatternFly UI
the harness serves.
Harvest and capture do not decide whether an edit is kept.
"""

from .capture import open_session, record_answer

__all__ = ["open_session", "record_answer"]
