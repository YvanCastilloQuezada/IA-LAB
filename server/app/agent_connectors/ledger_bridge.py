"""Transport-neutral LO-03E bridge from normalized agent events to a durable sink.

The sink is expected to be implemented by LO-02's local transactional outbox.
This module deliberately performs no HTTP, filesystem, database, or background work.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Mapping, Protocol

from .contracts import NormalizedAgentEvent
from .evidence import sanitize_evidence


class LedgerBridgeError(ValueError):
    pass


class EventSink(Protocol):
    """Minimal LO-02 adapter contract. Implementations must persist before returning."""
    def enqueue(self, *, producer_id: str, idempotency_key: str, event: Mapping[str, Any]) -> Any:
        ...


@dataclass(frozen=True, slots=True)
class EnqueueReceipt:
    event_id: str
    idempotency_key: str
    status: str
    sink_receipt: Any = None


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


class AgentEventLedgerBridge:
    """Validate and enqueue already-normalized events; never publish directly to HTTP."""
    def __init__(self, sink: EventSink, *, max_event_bytes: int = 64 * 1024) -> None:
        if sink is None or not callable(getattr(sink, "enqueue", None)):
            raise LedgerBridgeError("sink must implement enqueue")
        if not isinstance(max_event_bytes, int) or max_event_bytes <= 0:
            raise LedgerBridgeError("max_event_bytes must be a positive integer")
        self._sink = sink
        self._max_event_bytes = max_event_bytes

    def enqueue(self, event: NormalizedAgentEvent) -> EnqueueReceipt:
        if not isinstance(event, NormalizedAgentEvent):
            raise LedgerBridgeError("event must be a NormalizedAgentEvent")
        if event.schema_version != "IA-LAB-AGENT-EVENT-1":
            raise LedgerBridgeError("unsupported event schema_version")
        if not event.producer_id or not event.source_instance_id or not event.event_id:
            raise LedgerBridgeError("event identity fields are required")

        # Defense in depth: sanitize payload again at the persistence boundary.
        original_payload = dict(event.payload)
        original_data = original_payload.get("data", {})
        if not isinstance(original_data, Mapping):
            raise LedgerBridgeError("event payload data must be a mapping")
        safe_data = sanitize_evidence(
            dict(original_data),
            evidence_status=event.evidence_status,
            max_bytes=self._max_event_bytes,
        )
        record = event.to_dict()
        record_payload = dict(record["payload"])
        record_payload["data"] = safe_data.data
        record_payload["evidence"] = {
            "redactions": safe_data.redactions,
            "canonical_sha256": safe_data.canonical_sha256,
            "byte_length": safe_data.byte_length,
            "status": safe_data.evidence_status,
        }
        record["payload"] = record_payload

        encoded = _canonical(record)
        if len(encoded) > self._max_event_bytes:
            raise LedgerBridgeError("normalized event exceeds configured size limit")

        # Stable key is preserved across retries; never regenerate it per attempt.
        idempotency_key = hashlib.sha256(
            f"{event.producer_id}:{event.source_instance_id}:{event.event_id}".encode("utf-8")
        ).hexdigest()
        receipt = self._sink.enqueue(
            producer_id=event.producer_id,
            idempotency_key=idempotency_key,
            event=record,
        )
        if not isinstance(receipt, Mapping):
            raise LedgerBridgeError("sink receipt must be a mapping")
        status = receipt.get("status")
        if status not in {"queued", "duplicate", "conflict"}:
            raise LedgerBridgeError("sink returned an unknown receipt status")
        return EnqueueReceipt(
            event_id=event.event_id,
            idempotency_key=idempotency_key,
            status=status,
            sink_receipt=receipt,
        )
