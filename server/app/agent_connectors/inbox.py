"""Transport-neutral contract for durable LO-04 observation ingestion.

The Inbox is distinct from the normalized Activity Event Outbox. Implementations
must commit an observation before returning an accepted/duplicate receipt.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from .contracts import AgentObservation


@dataclass(frozen=True, slots=True)
class ObservationInboxReceipt:
    connector_id: str
    observation_id: str
    status: str
    canonical_sha256: str

    def __post_init__(self) -> None:
        for name in ("connector_id", "observation_id", "canonical_sha256"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                raise ValueError(f"{name} must be a non-empty string without outer whitespace")
        if self.status not in {"accepted", "duplicate", "conflict"}:
            raise ValueError("status must be accepted, duplicate, or conflict")


@runtime_checkable
class ObservationInbox(Protocol):
    """Durable raw-observation queue; no normalization or network delivery."""

    def put(
        self,
        *,
        connector_id: str,
        observation: AgentObservation,
    ) -> ObservationInboxReceipt:
        """Commit an observation or return duplicate/conflict for its stable identity."""

    def collect_pending(
        self,
        *,
        connector_id: str,
        limit: int = 100,
    ) -> tuple[AgentObservation, ...]:
        """Return a bounded, non-destructive snapshot ordered by durable insertion."""

    def acknowledge(
        self,
        *,
        connector_id: str,
        observation_ids: tuple[str, ...],
    ) -> int:
        """Idempotently mark matching pending records acknowledged after Outbox commit."""

    def get_stats(self, *, connector_id: str | None = None) -> dict[str, int]:
        """Return counts by Inbox state without exposing observation payloads."""
