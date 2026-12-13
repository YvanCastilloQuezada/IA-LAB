"""Safe LO-03 connector polling and persistence lifecycle.

Polling is serialized per lifecycle instance. Observations are acknowledged only
after durable enqueue (or an idempotent duplicate); the outbound Publisher is
never invoked here.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from threading import Lock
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
    diagnostics: tuple[dict[str, Any], ...] = field(default_factory=tuple)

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
            "diagnostics": list(self.diagnostics),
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
        # Protect this coordinator from overlapping poll cycles in this process.
        self._poll_lock = Lock()

    def poll_once(self) -> dict[str, Any]:
        with self._poll_lock:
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

    @staticmethod
    def _diagnostic(phase: str, error: Exception, observation_id: str | None = None) -> dict[str, Any]:
        # Do not persist exception messages: they may contain credentials or payload data.
        item: dict[str, Any] = {
            "phase": phase,
            "error_type": type(error).__name__,
        }
        if observation_id is not None:
            item["observation_id"] = observation_id
        return item

    def _poll_connector(self, connector: AgentConnector) -> ConnectorPollResult:
        connector_id = connector.connector_id
        try:
            if not connector.health():
                return ConnectorPollResult(
                    connector_id, "unavailable", errors=1,
                    detail="connector health check returned false",
                    diagnostics=({"phase": "health", "error_type": "ConnectorUnavailable"},),
                )
            collect_pending = getattr(connector, "collect_pending", None)
            acknowledge = getattr(connector, "acknowledge", None)
            if not callable(collect_pending) or not callable(acknowledge):
                return ConnectorPollResult(
                    connector_id,
                    "unsupported_lifecycle",
                    errors=1,
                    detail="connector must implement collect_pending() and acknowledge()",
                    diagnostics=({"phase": "capability_check", "error_type": "UnsupportedLifecycle"},),
                )
            observations = tuple(collect_pending())
        except Exception as exc:
            return ConnectorPollResult(
                connector_id, "connector_error", errors=1,
                detail="connector health or collection failed",
                diagnostics=(self._diagnostic("collection", exc),),
            )

        persisted = acknowledged = duplicates = conflicts = errors = 0
        diagnostics: list[dict[str, Any]] = []
        for observation in observations:
            if not isinstance(observation, AgentObservation):
                errors += 1
                diagnostics.append({
                    "phase": "validation",
                    "error_type": "InvalidObservation",
                })
                continue
            observation_id = observation.observation_id
            try:
                event = normalize_observation(
                    observation,
                    producer_id=self._producer_id,
                    source_instance_id=observation.session.source_instance_id,
                )
            except Exception as exc:
                errors += 1
                diagnostics.append(self._diagnostic("normalization", exc, observation_id))
                continue
            try:
                receipt = self._bridge.enqueue(event)
            except Exception as exc:
                errors += 1
                diagnostics.append(self._diagnostic("persistence", exc, observation_id))
                continue
            if receipt.status == "conflict":
                conflicts += 1
                diagnostics.append({
                    "phase": "persistence",
                    "error_type": "IdempotencyConflict",
                    "observation_id": observation_id,
                })
                continue
            if receipt.status not in {"queued", "duplicate"}:
                errors += 1
                diagnostics.append({
                    "phase": "persistence",
                    "error_type": "UnexpectedReceiptStatus",
                    "observation_id": observation_id,
                })
                continue
            persisted += 1
            if receipt.status == "duplicate":
                duplicates += 1
            try:
                removed = acknowledge((observation_id,))
                if removed != 1:
                    errors += 1
                    diagnostics.append({
                        "phase": "acknowledgement",
                        "error_type": "AcknowledgementCountMismatch",
                        "observation_id": observation_id,
                    })
                else:
                    acknowledged += 1
            except Exception as exc:
                errors += 1
                diagnostics.append(self._diagnostic("acknowledgement", exc, observation_id))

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
            diagnostics=tuple(diagnostics),
        )
