"""Base connector interface and declared capability model."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Iterable

from .contracts import AgentObservation


@dataclass(frozen=True, slots=True)
class ConnectorCapabilities:
    identity: bool = False
    sessions: bool = False
    instructions: bool = False
    tool_activity: bool = False
    results: bool = False

    def as_dict(self) -> dict[str, bool]:
        return {
            "identity": self.identity,
            "sessions": self.sessions,
            "instructions": self.instructions,
            "tool_activity": self.tool_activity,
            "results": self.results,
        }


class AgentConnector(ABC):
    """A connector exposes observations; it does not write to the Ledger."""
    connector_id: str
    display_name: str
    capabilities: ConnectorCapabilities

    @abstractmethod
    def health(self) -> bool:
        """Return whether this connector can currently accept/read observations."""

    @abstractmethod
    def collect(self) -> Iterable[AgentObservation]:
        """Return observations obtained from the connector's source."""
