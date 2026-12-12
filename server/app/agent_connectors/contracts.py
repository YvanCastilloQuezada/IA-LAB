"""Stable, transport-neutral contracts for IA-LAB agent connectors (LO-03A)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any, Mapping


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _required(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError(f"{field_name} must be a non-empty string without outer whitespace")
    return value


class ObservationKind(StrEnum):
    SESSION_STARTED = "session_started"
    SESSION_ENDED = "session_ended"
    INSTRUCTION_RECEIVED = "instruction_received"
    TOOL_INVOKED = "tool_invoked"
    TOOL_COMPLETED = "tool_completed"
    TOOL_FAILED = "tool_failed"
    AGENT_RESULT = "agent_result"
    AGENT_ERROR = "agent_error"


class EvidenceStatus(StrEnum):
    OBSERVED = "observed"
    REPORTED = "reported"
    INFERRED = "inferred"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class AgentIdentity:
    agent_id: str
    provider: str
    display_name: str | None = None
    version: str | None = None

    def __post_init__(self) -> None:
        _required(self.agent_id, "agent_id")
        _required(self.provider, "provider")
        if self.display_name is not None and not self.display_name.strip():
            raise ValueError("display_name cannot be blank")


@dataclass(frozen=True, slots=True)
class AgentSession:
    session_id: str
    agent_id: str
    source_instance_id: str
    started_at: str = field(default_factory=utc_now_iso)

    def __post_init__(self) -> None:
        _required(self.session_id, "session_id")
        _required(self.agent_id, "agent_id")
        _required(self.source_instance_id, "source_instance_id")
        _required(self.started_at, "started_at")


@dataclass(frozen=True, slots=True)
class AgentObservation:
    """Raw connector observation. `data` must contain metadata, not secrets or file bodies."""
    observation_id: str
    kind: ObservationKind
    agent: AgentIdentity
    session: AgentSession
    occurred_at: str
    evidence_status: EvidenceStatus
    source: str
    instruction_id: str | None = None
    tool_name: str | None = None
    operation: str | None = None
    result_status: str | None = None
    evidence_ref: str | None = None
    # Correlation metadata is optional: absent means unknown, never inferred.
    work_item_id: str | None = None
    correlation_id: str | None = None
    parent_event_id: str | None = None
    tool_invocation_id: str | None = None
    runtime_id: str | None = None
    model_id: str | None = None
    process_pid: int | None = None
    gpu_uuid: str | None = None
    repository: str | None = None
    branch: str | None = None
    git_head: str | None = None
    file_path: str | None = None
    change_kind: str | None = None
    before_sha256: str | None = None
    after_sha256: str | None = None
    data: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _required(self.observation_id, "observation_id")
        _required(self.occurred_at, "occurred_at")
        _required(self.source, "source")
        if self.session.agent_id != self.agent.agent_id:
            raise ValueError("session.agent_id must match agent.agent_id")
        if self.kind in (ObservationKind.TOOL_INVOKED, ObservationKind.TOOL_COMPLETED, ObservationKind.TOOL_FAILED):
            _required(self.tool_name or "", "tool_name")
        if not isinstance(self.data, Mapping):
            raise ValueError("data must be a mapping")

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["kind"] = self.kind.value
        result["evidence_status"] = self.evidence_status.value
        return result


@dataclass(frozen=True, slots=True)
class NormalizedAgentEvent:
    """Canonical LO-03 event; intentionally not coupled to Event Ledger V2 yet."""
    schema_version: str
    event_id: str
    event_type: str
    occurred_at: str
    producer_id: str
    source_instance_id: str
    agent_id: str
    session_id: str
    evidence_status: str
    source: str
    summary: str
    instruction_id: str | None = None
    tool_name: str | None = None
    operation: str | None = None
    result_status: str | None = None
    evidence_ref: str | None = None
    work_item_id: str | None = None
    correlation_id: str | None = None
    parent_event_id: str | None = None
    tool_invocation_id: str | None = None
    runtime_id: str | None = None
    model_id: str | None = None
    process_pid: int | None = None
    gpu_uuid: str | None = None
    repository: str | None = None
    branch: str | None = None
    git_head: str | None = None
    file_path: str | None = None
    change_kind: str | None = None
    before_sha256: str | None = None
    after_sha256: str | None = None
    payload: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
