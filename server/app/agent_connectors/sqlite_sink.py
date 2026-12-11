"""Synchronous SQLite sink for LO-03 normalized agent events."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fastapi import HTTPException

from app.project_memory import ActivityEventInput, persist_activity_event


class SQLiteActivityEventSink:
    """Persist normalized agent events through the canonical Event Ledger service."""

    def enqueue(
        self,
        *,
        producer_id: str,
        idempotency_key: str,
        event: Mapping[str, Any],
    ) -> dict[str, Any]:
        if not producer_id or producer_id != producer_id.strip():
            raise ValueError("producer_id is required and must not have outer whitespace")

        if not idempotency_key or idempotency_key != idempotency_key.strip():
            raise ValueError("idempotency_key is required and must not have outer whitespace")

        payload = event.get("payload")
        if not isinstance(payload, Mapping):
            raise ValueError("normalized event payload must be a mapping")

        # Preserve LO-03 fields that do not have dedicated V2 columns.
        ledger_payload = dict(payload)
        for name in (
            "event_id",
            "occurred_at",
            "instruction_id",
            "operation",
            "result_status",
            "evidence_ref",
            "evidence_status",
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
            "tool_name": event.get("tool_name"),
            "payload": ledger_payload,
            "redaction_status": "not_assessed",
        })

        try:
            result = persist_activity_event(ledger_event)
        except HTTPException as exc:
            if exc.status_code == 409:
                return {
                    "status": "conflict",
                    "detail": exc.detail,
                }
            raise

        if result.get("duplicate") is True:
            status = "duplicate"
        elif result.get("recorded") is True:
            status = "recorded"
        else:
            raise RuntimeError(
                "Event Ledger returned an unrecognized persistence result"
            )

        return {
            "status": status,
            "event_id": result.get("event_id"),
            "duplicate": status == "duplicate",
            "recorded": status == "recorded",
        }
