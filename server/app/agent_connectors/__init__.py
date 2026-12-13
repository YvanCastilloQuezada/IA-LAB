"""IA-LAB LO-03 agent connector contracts and registry."""
from .base import AgentConnector, ConnectorCapabilities
from .contracts import (
    AgentIdentity,
    AgentObservation,
    AgentSession,
    EvidenceStatus,
    NormalizedAgentEvent,
    ObservationKind,
)
from .normalizer import normalize_observation
from .registry import ConnectorRegistry, ConnectorRegistryError
from .lifecycle import ConnectorLifecycle, ConnectorPollResult
from .inbox import ObservationInbox, ObservationInboxReceipt
from .sqlite_inbox import (
    InboxCapacityExceeded,
    ObservationInboxError,
    SQLiteInboxConnector,
    SQLiteObservationInbox,
)

__all__ = [
    "AgentConnector", "ConnectorCapabilities", "AgentIdentity", "AgentObservation",
    "AgentSession", "EvidenceStatus", "NormalizedAgentEvent", "ObservationKind",
    "normalize_observation", "ConnectorRegistry", "ConnectorRegistryError",
    "ConnectorLifecycle", "ConnectorPollResult", "ObservationInbox",
    "ObservationInboxReceipt", "SQLiteObservationInbox", "SQLiteInboxConnector",
    "ObservationInboxError", "InboxCapacityExceeded",
]
