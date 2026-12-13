import hashlib

import pytest

from app.agent_connectors.sqlite_sink import SQLiteActivityEventSink
from app.local_observer_outbox import SQLiteEventOutbox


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
                "canonical_sha256": hashlib.sha256(b'{"exit_code":0}').hexdigest(),
                "byte_length": len(b'{"exit_code":0}'),
                "status": "reported",
            },
        },
    }


@pytest.fixture
def sink(tmp_path, monkeypatch):
    return SQLiteActivityEventSink(
        outbox=SQLiteEventOutbox(tmp_path / "local-outbox.sqlite3")
    )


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

    assert first["status"] == "queued"
    assert first["recorded"] is False
    assert first["duplicate"] is False
    assert first["event_id"] == event["event_id"]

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
    assert first["status"] == "queued"

    conflict = sink.enqueue(
        producer_id="ia-lab",
        idempotency_key="conflict-key-001",
        event=sample_event(summary="different content"),
    )

    assert conflict["status"] == "conflict"
    assert "detail" in conflict


def test_sqlite_sink_maps_lo03_metadata_into_outbox(tmp_path):
    outbox = SQLiteEventOutbox(tmp_path / "mapping-outbox.sqlite3")
    result = SQLiteActivityEventSink(outbox=outbox).enqueue(
        producer_id="ia-lab", idempotency_key="mapping-key-001",
        event=sample_event(),
    )
    pending = outbox.list_pending()
    assert result["status"] == "queued"
    assert len(pending) == 1
    payload = pending[0]["event"]["payload"]
    assert payload["lo03_event_id"] == "normalized-event-001"
    assert payload["lo03_occurred_at"] == "2026-12-10T12:00:00Z"
    assert payload["lo03_instruction_id"] == "instruction-001"
    assert payload["lo03_operation"] == "execute"
    assert payload["lo03_result_status"] == "completed"
    assert payload["lo03_evidence_ref"] == "evidence-001"
    assert payload["lo03_evidence_status"] == "reported"
    assert payload["lo03_schema_version"] == "IA-LAB-AGENT-EVENT-1"


def test_sqlite_sink_does_not_write_central_ledger(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("central ledger persistence must not be called")
    monkeypatch.setattr("app.project_memory.persist_activity_event", forbidden)
    outbox = SQLiteEventOutbox(tmp_path / "only-outbox.sqlite3")
    result = SQLiteActivityEventSink(outbox=outbox).enqueue(
        producer_id="ia-lab", idempotency_key="outbox-only",
        event=sample_event(),
    )
    assert result["status"] == "queued"
    assert len(outbox.list_pending()) == 1


def test_sqlite_sink_rejects_non_mapping_payload(sink):
    event = sample_event()
    event["payload"] = ["invalid"]

    with pytest.raises(ValueError, match="payload"):
        sink.enqueue(
            producer_id="ia-lab",
            idempotency_key="invalid-payload-001",
            event=event,
        )
