"""Thread-safe in-process registry for explicitly registered agent connectors."""
from __future__ import annotations

from threading import RLock
from typing import Iterable

from .base import AgentConnector


class ConnectorRegistryError(ValueError):
    pass


class ConnectorRegistry:
    def __init__(self) -> None:
        self._connectors: dict[str, AgentConnector] = {}
        self._lock = RLock()

    def register(self, connector: AgentConnector) -> None:
        connector_id = getattr(connector, "connector_id", None)
        if not isinstance(connector_id, str) or not connector_id.strip() or connector_id != connector_id.strip():
            raise ConnectorRegistryError("connector_id must be a non-empty string without outer whitespace")
        if not isinstance(getattr(connector, "display_name", None), str) or not connector.display_name.strip():
            raise ConnectorRegistryError("display_name must be a non-empty string")
        with self._lock:
            if connector_id in self._connectors:
                raise ConnectorRegistryError(f"connector already registered: {connector_id}")
            self._connectors[connector_id] = connector

    def unregister(self, connector_id: str) -> bool:
        with self._lock:
            return self._connectors.pop(connector_id, None) is not None

    def get(self, connector_id: str) -> AgentConnector:
        with self._lock:
            try:
                return self._connectors[connector_id]
            except KeyError as exc:
                raise ConnectorRegistryError(f"unknown connector: {connector_id}") from exc

    def list_connectors(self) -> list[dict[str, object]]:
        with self._lock:
            connectors = tuple(self._connectors.values())
        return [
            {
                "connector_id": item.connector_id,
                "display_name": item.display_name,
                "available": bool(item.health()),
                "capabilities": item.capabilities.as_dict(),
            }
            for item in sorted(connectors, key=lambda value: value.connector_id)
        ]

    def snapshot(self) -> tuple[AgentConnector, ...]:
        """Return a stable connector snapshot for non-destructive lifecycle polling."""
        with self._lock:
            return tuple(self._connectors[key] for key in sorted(self._connectors))

    def collect_all(self) -> Iterable:
        with self._lock:
            connectors = tuple(self._connectors.values())
        for connector in connectors:
            if connector.health():
                yield from connector.collect()
