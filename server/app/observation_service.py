"""Explicit, loss-resistant orchestration for IA-LAB observations."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from .agent_connectors.ledger_bridge import AgentEventLedgerBridge
from .agent_connectors.normalizer import normalize_observation
from .agent_connectors.registry import ConnectorRegistry, ConnectorRegistryError
from .local_observer import scan_worktree, persist_observer_scan


class ObservationServiceError(RuntimeError):
    pass


class ObservationService:
    def __init__(
        self,
        *,
        registry: ConnectorRegistry,
        bridge: AgentEventLedgerBridge,
        outbox: SQLiteEventOutbox,
        producer_id: str = "ia-lab",
    ) -> None:
        if not producer_id or producer_id != producer_id.strip():
            raise ValueError("producer_id must be non-empty without outer whitespace")

        self.registry = registry
        self.bridge = bridge
        self.outbox = outbox
        self.producer_id = producer_id

    def status(self) -> dict[str, Any]:
        return {
            "service": "observation-service",
            "available": True,
            "producer_id": self.producer_id,
            "connector_count": len(self.registry.list_connectors()),
            "local_observer_configured": bool(
                os.getenv("IA_LAB_OBSERVER_ROOT", "").strip()
            ),
            "automatic_collection": False,
            "automatic_scanning": False,
        }

    def list_connectors(self) -> list[dict[str, Any]]:
        return self.registry.list_connectors()

    def collect_connector(self, connector_id: str) -> dict[str, Any]:
        try:
            connector = self.registry.get(connector_id)
        except ConnectorRegistryError:
            raise

        if not connector.health():
            raise ObservationServiceError("Connector is not healthy")

        collect_pending = getattr(connector, "collect_pending", None)
        acknowledge = getattr(connector, "acknowledge", None)

        if not callable(collect_pending) or not callable(acknowledge):
            raise ObservationServiceError(
                "Connector does not implement safe collect_pending/acknowledge"
            )

        observations = tuple(collect_pending())
        results: list[dict[str, Any]] = []
        queued = 0
        duplicates = 0
        conflicts = 0
        failed = 0
        acknowledged = 0

        for observation in observations:
            observation_id = getattr(observation, "observation_id", None)
            was_acknowledged = False

            try:
                source_instance_id = observation.session.source_instance_id
                event = normalize_observation(
                    observation,
                    producer_id=self.producer_id,
                    source_instance_id=source_instance_id,
                )
                receipt = self.bridge.enqueue(event)
                persistence_status = receipt.status

                if persistence_status in ("queued", "duplicate"):
                    removed = acknowledge([observation_id])
                    if removed != 1:
                        raise ObservationServiceError(
                            "Outbox accepted the event but queue acknowledgement "
                            f"removed {removed} observations; expected 1"
                        )
                    acknowledged += 1
                    was_acknowledged = True
                    queued += int(persistence_status == "queued")
                    duplicates += int(persistence_status == "duplicate")
                elif persistence_status == "conflict":
                    conflicts += 1
                else:
                    failed += 1

                results.append({
                    "observation_id": observation_id,
                    "event_id": receipt.event_id,
                    "status": persistence_status,
                    "acknowledged": was_acknowledged,
                })

            except Exception as exc:
                failed += 1
                results.append({
                    "observation_id": observation_id,
                    "status": "failed",
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                    "acknowledged": False,
                })

        if failed or conflicts:
            overall = "partial_failure" if queued or duplicates else "failed"
        else:
            overall = "completed"

        return {
            "connector_id": connector_id,
            "status": overall,
            "attempted_count": len(observations),
            "queued_count": queued,
            "recorded_count": 0,
            "duplicate_count": duplicates,
            "conflict_count": conflicts,
            "failed_count": failed,
            "acknowledged_count": acknowledged,
            "pending_preserved_on_failure": True,
            "results": results,
        }

    def _configured_repository(self) -> Path:
        configured = os.getenv("IA_LAB_OBSERVER_ROOT", "").strip()
        if not configured:
            raise ObservationServiceError(
                "IA_LAB_OBSERVER_ROOT is not configured"
            )

        try:
            root = Path(configured).expanduser().resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise ObservationServiceError(
                "Configured observer root cannot be resolved"
            ) from exc

        if not root.is_dir():
            raise ObservationServiceError(
                "Configured observer root is not a directory"
            )

        return root

    def scan_local_repository(self) -> dict[str, Any]:
        root = self._configured_repository()
        return scan_worktree(
            root,
            producer_id="ia-lab-local-observer",
            source_instance_id="ia-lab-local",
        )

    def persist_local_repository_scan(self) -> dict[str, Any]:
        root = self._configured_repository()
        return persist_observer_scan(
            root,
            producer_id="ia-lab-local-observer",
            source_instance_id="ia-lab-local",
            outbox=self.outbox,
        )
