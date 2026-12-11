"""Explicit-input generic adapter. It never discovers or executes agent tools."""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from threading import RLock
from typing import Any

from ..base import AgentConnector, ConnectorCapabilities
from ..contracts import AgentIdentity, AgentObservation, AgentSession, EvidenceStatus, ObservationKind


class GenericObservationError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class GenericConnectorConfig:
    connector_id: str
    display_name: str
    source: str
    agent: AgentIdentity
    source_instance_id: str


class GenericAgentConnector(AgentConnector):
    """Receives already-observed records from a trusted caller.

    This adapter deliberately has no filesystem, shell, network, or agent-runtime
    integration. The caller must provide explicit evidence status and timestamps.
    """
    def __init__(self, config: GenericConnectorConfig) -> None:
        for name in ("connector_id", "display_name", "source", "source_instance_id"):
            value = getattr(config, name)
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                raise GenericObservationError(f"{name} must be a non-empty string without outer whitespace")
        self.connector_id = config.connector_id
        self.display_name = config.display_name
        self.source = config.source
        self.agent = config.agent
        self.source_instance_id = config.source_instance_id
        self.capabilities = ConnectorCapabilities(
            identity=True, sessions=True, instructions=True, tool_activity=True, results=True
        )
        self._pending: list[AgentObservation] = []
        self._pending_lock = RLock()

    def health(self) -> bool:
        return True

    def ingest(self, record: Mapping[str, Any]) -> AgentObservation:
        if not isinstance(record, Mapping):
            raise GenericObservationError("record must be a mapping")
        required = ("observation_id", "kind", "session_id", "occurred_at", "evidence_status")
        missing = [key for key in required if key not in record]
        if missing:
            raise GenericObservationError(f"missing required fields: {', '.join(missing)}")
        try:
            kind = ObservationKind(record["kind"])
            evidence = EvidenceStatus(record["evidence_status"])
        except (TypeError, ValueError) as exc:
            raise GenericObservationError("unknown observation kind or evidence status") from exc
        session = AgentSession(
            session_id=record["session_id"],
            agent_id=self.agent.agent_id,
            source_instance_id=self.source_instance_id,
            started_at=record.get("session_started_at") or record["occurred_at"],
        )
        data = record.get("data", {})
        if not isinstance(data, Mapping):
            raise GenericObservationError("data must be a mapping")
        observation = AgentObservation(
            observation_id=record["observation_id"],
            kind=kind,
            agent=self.agent,
            session=session,
            occurred_at=record["occurred_at"],
            evidence_status=evidence,
            source=self.source,
            instruction_id=record.get("instruction_id"),
            tool_name=record.get("tool_name"),
            operation=record.get("operation"),
            result_status=record.get("result_status"),
            evidence_ref=record.get("evidence_ref"),
            data=dict(data),
        )
        with self._pending_lock:
            if any(
                item.observation_id == observation.observation_id
                for item in self._pending
            ):
                raise GenericObservationError(
                    f"observation already pending: {observation.observation_id}"
                )
            self._pending.append(observation)
        return observation

    def collect(self) -> Iterable[AgentObservation]:
        """Legacy destructive collection; preserved for compatibility."""
        with self._pending_lock:
            batch, self._pending = self._pending, []
        return tuple(batch)

    def collect_pending(self) -> tuple[AgentObservation, ...]:
        """Return a snapshot without removing observations from the queue."""
        with self._pending_lock:
            return tuple(self._pending)

    def acknowledge(self, observation_ids: Iterable[str]) -> int:
        """Remove only explicitly acknowledged pending observations."""
        ids = tuple(observation_ids)

        if any(
            not isinstance(item, str)
            or not item.strip()
            or item != item.strip()
            for item in ids
        ):
            raise GenericObservationError(
                "observation_ids must contain non-empty strings without outer whitespace"
            )

        selected = set(ids)
        if not selected:
            return 0

        with self._pending_lock:
            before = len(self._pending)
            self._pending = [
                item for item in self._pending
                if item.observation_id not in selected
            ]
            return before - len(self._pending)
