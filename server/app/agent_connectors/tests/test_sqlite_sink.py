import pytest
from fastapi import HTTPException

from app.agent_connectors.sqlite_sink import SQLiteActivityEventSink
from app.agent_connectors import sqlite_sink


def sample_event(*, summary="agent-x: agent_result"):
    return {
        "schema_version": "IA-LAB-AGENT-EVENT-1",
        "event_id": "normalized-event-001",
        "event_type": "agent_agent_result",
        "occurred_at": "2026-12-10T12:00:00Z",
        "producer_id": "ia-lab",
        "source_instance_id": "host-test",
        "agent_id": "agent-x",
        "session_id": "session-x",
        "evidence_status": "reported",
        "source": "generic_adapter",
        "summary": summary,
        "instruction_id": "instruction-001",
        "tool_name": "pytest",
        "operation": "execute",
        "result_status": "completed",
        "evidence_ref": "evidence-001",
        "payload": {
            "connector_observation_id": "obs-001",
            "data": {"exit_code": 0},
            "evidence": {
                "redactions": 0,
                "canonical_sha256": "a" * 64,
                "byte_length": 14,
                "status": "reported",
            },
        },
    }


@pytest.fixture
def sink(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "IA_LAB_MEMORY_DB",
        str(tmp_path / "activity-events.sqlite3"),
    )
    return SQLiteActivityEventSink()


def test_sqlite_sink_records_event_and_replay_is_duplicate(sink):
    event = sample_event()

    first = sink.enqueue(
        producer_id="ia-lab",
        idempotency_key="stable-key-001",
        event=event,
    )
    second = sink.enqueue(
        producer_id="ia-lab",
        idempotency_key="stable-key-001",
        event=event,
    )

    assert first["status"] == "recorded"
    assert first["recorded"] is True
    assert first["duplicate"] is False
    assert first["event_id"]

    assert second["status"] == "duplicate"
    assert second["duplicate"] is True
    assert second["recorded"] is False
    assert second["event_id"] == first["event_id"]


def test_sqlite_sink_reports_conflict_for_same_key_different_content(sink):
    first = sink.enqueue(
        producer_id="ia-lab",
        idempotency_key="conflict-key-001",
        event=sample_event(summary="first content"),
    )
    assert first["status"] == "recorded"

    conflict = sink.enqueue(
        producer_id="ia-lab",
        idempotency_key="conflict-key-001",
        event=sample_event(summary="different content"),
    )

    assert conflict["status"] == "conflict"
    assert "detail" in conflict


def test_sqlite_sink_maps_lo03_metadata_into_ledger_payload(monkeypatch):
    captured = {}

    def fake_persist(event):
        captured["event"] = event
        return {
            "recorded": True,
            "duplicate": False,
            "event_id": "ledger-event-001",
        }

    monkeypatch.setattr(sqlite_sink, "persist_activity_event", fake_persist)

    result = SQLiteActivityEventSink().enqueue(
        producer_id="ia-lab",
        idempotency_key="mapping-key-001",
        event=sample_event(),
    )

    ledger_event = captured["event"]
    assert ledger_event.schema_version == 2
    assert ledger_event.actor_type == "agent"
    assert ledger_event.actor_id == "agent-x"
    assert ledger_event.session_id == "session-x"
    assert ledger_event.tool_name == "pytest"

    payload = ledger_event.payload
    assert payload["lo03_event_id"] == "normalized-event-001"
    assert payload["lo03_occurred_at"] == "2026-12-10T12:00:00Z"
    assert payload["lo03_instruction_id"] == "instruction-001"
    assert payload["lo03_operation"] == "execute"
    assert payload["lo03_result_status"] == "completed"
    assert payload["lo03_evidence_ref"] == "evidence-001"
    assert payload["lo03_evidence_status"] == "reported"
    assert payload["lo03_schema_version"] == "IA-LAB-AGENT-EVENT-1"

    assert result["status"] == "recorded"


def test_sqlite_sink_propagates_non_conflict_http_errors(monkeypatch):
    def fake_persist(event):
        raise HTTPException(status_code=503, detail="storage unavailable")

    monkeypatch.setattr(sqlite_sink, "persist_activity_event", fake_persist)

    with pytest.raises(HTTPException) as exc:
        SQLiteActivityEventSink().enqueue(
            producer_id="ia-lab",
            idempotency_key="error-key-001",
            event=sample_event(),
        )

    assert exc.value.status_code == 503


def test_sqlite_sink_rejects_non_mapping_payload(sink):
    event = sample_event()
    event["payload"] = ["invalid"]

    with pytest.raises(ValueError, match="payload"):
        sink.enqueue(
            producer_id="ia-lab",
            idempotency_key="invalid-payload-001",
            event=event,
        )
