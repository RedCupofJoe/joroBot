"""Small SDK over the existing JoroBot services.

External applications submit experience, read memory, schedule a cycle,
and inspect or roll back a deployment. This module does not reimplement
the idle loop, the grader, or the promotion rules.
"""

from __future__ import annotations

from typing import Any

from .config import JoroConfig
from .eval.taxonomy import family_of
from .idle.cycle import scheduled_cycle
from .idle.interventions import select
from .ledger.memory import remember, search
from .ledger.permissions import LearningDenied
from .ledger.store import load_state, replay_events
from .rewriter.adapter_io import model_dirname
from .rewriter.deploy import rollback_deployed
from .rewriter.registry import read_identity, read_pointer


class JoroSDK:
    """A handle on one ``JoroConfig`` and the services that already use it."""

    def __init__(self, config: JoroConfig | None = None) -> None:
        self.config = config or JoroConfig()

    def submit_experience(
        self,
        content: str,
        *,
        memory_class: str = "episodic",
        outcome: str = "success",
        applicability: str = "",
        model_scope: str = "",
    ) -> str:
        return remember(
            self.config,
            memory_class=memory_class,
            content=content,
            outcome=outcome,
            applicability=applicability,
            model_scope=model_scope,
            provenance={"source": "sdk"},
        )

    def submit_outcome(
        self,
        content: str,
        *,
        success: bool,
        failure_class: str = "",
        model_scope: str = "",
    ) -> str:
        return remember(
            self.config,
            memory_class="episodic" if success else "experimental",
            content=content,
            outcome="success" if success else "rejected",
            applicability=failure_class,
            model_scope=model_scope,
            dedup_key=f"outcome:{failure_class}" if failure_class and not success else "",
            provenance={"source": "sdk", "success": success},
        )

    def retrieve_memory(self, query: str, *, memory_class: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
        return search(self.config, query, memory_class=memory_class, limit=limit)

    def diagnose(self, failure_counts: dict[str, int]) -> dict[str, Any]:
        """Classify failures and choose interventions with the shared policy."""

        families = {name: family_of(name) for name in failure_counts}
        chosen = select(failure_counts)
        return {
            "families": families,
            "interventions": [item.as_dict() for item in chosen],
        }

    def schedule_experiment(self, *, dry_run: bool = True, idle_minutes: float = 15.0) -> dict[str, Any] | None:
        return scheduled_cycle(self.config, dry_run=dry_run, idle_minutes=idle_minutes)

    def retrieve_evidence(self, limit: int = 20) -> dict[str, Any]:
        state = load_state(self.config)
        return {
            "events": replay_events(self.config, limit=limit),
            "steering": [
                {
                    "id": row.get("steering_id"),
                    "active": row.get("active"),
                    "simulated": row.get("simulated"),
                    "text": str(row.get("text") or "")[:180],
                }
                for row in (state.get("steering") or [])[:limit]
            ],
            "edits": [
                {
                    "id": row.get("edit_id"),
                    "status": row.get("status"),
                    "promotion_status": row.get("promotion_status"),
                }
                for row in (state.get("edits") or [])[:limit]
            ],
        }

    def inspect_deployment(self, model: str) -> dict[str, Any]:
        directory = self.config.lora_store / model_dirname(model)
        identity = read_identity(directory, model)
        return {
            "model": model,
            "deployed": read_pointer(directory),
            "revision": identity.revision,
            "directory": str(directory),
        }

    def rollback(self, model: str) -> str | None:
        if not self.config.allow_promotion:
            raise LearningDenied("rollback is not authorized")
        directory = self.config.lora_store / model_dirname(model)
        return rollback_deployed(directory)
