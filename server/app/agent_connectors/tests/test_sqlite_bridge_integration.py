from app.agent_connectors.contracts import (
    AgentIdentity,
    AgentObservation,
    AgentSession,
    EvidenceStatus,
    ObservationKind,
)
from app.agent_connectors.normalizer import normalize_observation
from app.agent_connectors.ledger_bridge import AgentEventLedgerBridge
from app.agent_connectors.sqlite_sink import SQLiteActivityEventSink


def make_normalized_event():
    observation = AgentObservation(
        observation_id="integration-observation-001",
        kind=ObservationKind.AGENT_RESULT,
        agent=AgentIdentity(
            agent_id="integration-agent",
            provider="generic",
            display_name="Integration Agent",
            version="1.0",
        ),
        session=AgentSession(
            session_id="integration-session-001",
            agent_id="integration-agent",
            source_instance_id="integration-host",
        ),
        occurred_at="2026-12-10T12:00:00Z",
        evidence_status=EvidenceStatus.OBSERVED,
        source="integration_test",
        instruction_id="instruction-integration-001",
        result_status="completed",
        data={"result": "integration-ok", "exit_code": 0},
    )

    return normalize_observation(
        observation,
        producer_id="ia-lab-integration",
        source_instance_id="integration-host",
    )


def test_full_lo03_bridge_to_sqlite_ledger_flow(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "IA_LAB_MEMORY_DB",
        str(tmp_path / "integration-ledger.sqlite3"),
    )

    bridge = AgentEventLedgerBridge(sink=SQLiteActivityEventSink())
    event = make_normalized_event()

    first = bridge.enqueue(event)
    second = bridge.enqueue(event)

    assert first.status == "recorded"
    assert first.sink_receipt["recorded"] is True
    assert first.sink_receipt["event_id"]

    assert second.status == "duplicate"
    assert second.sink_receipt["duplicate"] is True
    assert second.sink_receipt["event_id"] == first.sink_receipt["event_id"]


def test_full_flow_preserves_normalized_event_identity(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "IA_LAB_MEMORY_DB",
        str(tmp_path / "identity-ledger.sqlite3"),
    )

    bridge = AgentEventLedgerBridge(sink=SQLiteActivityEventSink())
    event = make_normalized_event()

    receipt = bridge.enqueue(event)

    assert receipt.event_id == event.event_id
    assert receipt.idempotency_key
    assert receipt.status == "recorded"
