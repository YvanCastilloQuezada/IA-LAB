"""Safe LO-03 connector polling and persistence lifecycle.

This coordinator uses non-destructive collection and acknowledges observations only
after the local sink confirms durable enqueue (or an idempotent duplicate).
It never invokes the outbound Publisher.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .base import AgentConnector
from .contracts import AgentObservation
from .ledger_bridge import AgentEventLedgerBridge
from .normalizer import normalize_observation
from .registry import ConnectorRegistry


@dataclass(frozen=True, slots=True)
class ConnectorPollResult:
    connector_id: str
    status: str
    collected: int = 0
    persisted: int = 0
    acknowledged: int = 0
    duplicates: int = 0
    conflicts: int = 0
    errors: int = 0
    detail: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "connector_id": self.connector_id,
            "status": self.status,
            "collected": self.collected,
            "persisted": self.persisted,
            "acknowledged": self.acknowledged,
            "duplicates": self.duplicates,
            "conflicts": self.conflicts,
            "errors": self.errors,
            "detail": self.detail,
        }


class ConnectorLifecycle:
    """Poll registered connectors without losing unpersisted observations."""

    def __init__(
        self,
        registry: ConnectorRegistry,
        bridge: AgentEventLedgerBridge,
        *,
        producer_id: str,
    ) -> None:
        if not isinstance(producer_id, str) or not producer_id.strip() or producer_id != producer_id.strip():
            raise ValueError("producer_id must be a non-empty string without outer whitespace")
        self._registry = registry
        self._bridge = bridge
        self._producer_id = producer_id

    def poll_once(self) -> dict[str, Any]:
        results = [
            self._poll_connector(connector)
            for connector in self._registry.snapshot()
        ]
        totals = {
            key: sum(getattr(item, key) for item in results)
            for key in (
                "collected", "persisted", "acknowledged",
                "duplicates", "conflicts", "errors",
            )
        }
        return {
            "status": "completed_with_errors" if totals["errors"] or totals["conflicts"] else "completed",
            "connectors": [item.as_dict() for item in results],
            "totals": totals,
        }

    def _poll_connector(self, connector: AgentConnector) -> ConnectorPollResult:
        connector_id = connector.connector_id
        try:
            if not connector.health():
                return ConnectorPollResult(connector_id, "unavailable")
            collect_pending = getattr(connector, "collect_pending", None)
            acknowledge = getattr(connector, "acknowledge", None)
            if not callable(collect_pending) or not callable(acknowledge):
                return ConnectorPollResult(
                    connector_id,
                    "unsupported_lifecycle",
                    errors=1,
                    detail="connector must implement collect_pending() and acknowledge()",
                )
            observations = tuple(collect_pending())
        except Exception as exc:
            return ConnectorPollResult(
                connector_id, "connector_error", errors=1,
                detail=f"{type(exc).__name__}: {exc}",
            )

        persisted = acknowledged = duplicates = conflicts = errors = 0
        for observation in observations:
            if not isinstance(observation, AgentObservation):
                errors += 1
                continue
            try:
                event = normalize_observation(
                    observation,
                    producer_id=self._producer_id,
                    source_instance_id=observation.session.source_instance_id,
                )
                receipt = self._bridge.enqueue(event)
                if receipt.status == "conflict":
                    conflicts += 1
                    continue
                if receipt.status not in {"queued", "duplicate"}:
                    errors += 1
                    continue
                persisted += 1
                if receipt.status == "duplicate":
                    duplicates += 1
                removed = acknowledge((observation.observation_id,))
                if removed != 1:
                    errors += 1
                else:
                    acknowledged += 1
            except Exception:
                # Keep the source observation pending. A retry uses the same
                # deterministic event identity and bridge idempotency key.
                errors += 1

        status = "completed_with_errors" if errors or conflicts else "completed"
        return ConnectorPollResult(
            connector_id=connector_id,
            status=status,
            collected=len(observations),
            persisted=persisted,
            acknowledged=acknowledged,
            duplicates=duplicates,
            conflicts=conflicts,
            errors=errors,
        )
