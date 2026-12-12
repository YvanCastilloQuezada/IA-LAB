"""Synchronous adapter from LO-03 normalized events to the local Outbox."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.project_memory import ActivityEventInput
from app.local_observer_outbox import SQLiteEventOutbox


class SQLiteActivityEventSink:
    """Adapt normalized agent events into the durable local Activity Event Outbox."""

    def __init__(self, outbox: SQLiteEventOutbox | None = None) -> None:
        self.outbox = outbox or SQLiteEventOutbox()

    def enqueue(
        self, *, producer_id: str, idempotency_key: str,
        event: Mapping[str, Any],
    ) -> dict[str, Any]:
        if not producer_id or producer_id != producer_id.strip():
            raise ValueError("producer_id is required and must not have outer whitespace")
        if not idempotency_key or idempotency_key != idempotency_key.strip():
            raise ValueError("idempotency_key is required and must not have outer whitespace")
        payload = event.get("payload")
        if not isinstance(payload, Mapping):
            raise ValueError("normalized event payload must be a mapping")

        ledger_payload = dict(payload)
        for name in (
            "event_id", "occurred_at", "instruction_id", "operation",
            "result_status", "evidence_ref", "evidence_status",
            "work_item_id", "correlation_id", "parent_event_id",
            "tool_invocation_id", "runtime_id", "model_id", "process_pid",
            "gpu_uuid", "repository", "branch", "git_head", "file_path",
            "change_kind", "before_sha256", "after_sha256",
        ):
            if name in event:
                ledger_payload[f"lo03_{name}"] = event[name]
        ledger_payload["lo03_schema_version"] = event.get("schema_version")

        ledger_event = ActivityEventInput.model_validate({
            "schema_version": 2,
            "event_type": event.get("event_type"),
            "source": event.get("source"),
            "summary": event.get("summary"),
            "producer_id": producer_id,
            "source_instance_id": event.get("source_instance_id"),
            "idempotency_key": idempotency_key,
            "actor_type": "agent",
            "actor_id": event.get("agent_id"),
            "session_id": event.get("session_id"),
            "work_item_id": event.get("work_item_id"),
            "correlation_id": event.get("correlation_id"),
            "parent_event_id": event.get("parent_event_id"),
            "tool_name": event.get("tool_name"),
            "tool_invocation_id": event.get("tool_invocation_id"),
            "runtime_id": event.get("runtime_id"),
            "model_id": event.get("model_id"),
            "process_pid": event.get("process_pid"),
            "gpu_uuid": event.get("gpu_uuid"),
            "repository": event.get("repository"),
            "branch": event.get("branch"),
            "git_head": event.get("git_head"),
            "file_path": event.get("file_path"),
            "change_kind": event.get("change_kind"),
            "before_sha256": event.get("before_sha256"),
            "after_sha256": event.get("after_sha256"),
            "payload": ledger_payload,
            "redaction_status": (
                "redacted"
                if isinstance(payload.get("evidence"), Mapping)
                and payload["evidence"].get("redactions", 0) > 0
                else "sanitized"
                if isinstance(payload.get("evidence"), Mapping)
                and payload["evidence"].get("status") in {"observed", "reported", "inferred", "unknown"}
                else "not_assessed"
            ),
        })
        receipt = self.outbox.enqueue(
            ledger_event, producer_id=producer_id,
            idempotency_key=idempotency_key,
        )
        status = receipt.get("status")
        if status not in {"queued", "duplicate", "conflict"}:
            raise RuntimeError("Outbox returned an unrecognized receipt status")
        result = {
            "status": status,
            "event_id": receipt.get("event_id"),
            "outbox_id": receipt.get("outbox_id"),
            "duplicate": status == "duplicate",
            "recorded": False,
        }
        if status == "conflict":
            result["detail"] = receipt.get(
                "detail",
                "Idempotency identity conflict",
            )
        return result
