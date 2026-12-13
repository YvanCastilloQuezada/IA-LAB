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
from app.local_observer_outbox import SQLiteEventOutbox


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


def test_full_lo03_bridge_to_local_outbox_flow(tmp_path):
    outbox = SQLiteEventOutbox(tmp_path / "outbox.sqlite3")
    bridge = AgentEventLedgerBridge(sink=SQLiteActivityEventSink(outbox=outbox))
    event = make_normalized_event()

    first = bridge.enqueue(event)
    second = bridge.enqueue(event)

    assert first.status == "queued"
    assert first.sink_receipt["status"] == "queued"
    assert second.status == "duplicate"
    assert second.sink_receipt["status"] == "duplicate"
    assert second.idempotency_key == first.idempotency_key
    assert len(outbox.list_pending()) == 1


def test_full_flow_preserves_normalized_event_identity(tmp_path):
    outbox = SQLiteEventOutbox(tmp_path / "identity-outbox.sqlite3")
    bridge = AgentEventLedgerBridge(sink=SQLiteActivityEventSink(outbox=outbox))
    event = make_normalized_event()

    receipt = bridge.enqueue(event)

    assert receipt.event_id == event.event_id
    assert receipt.idempotency_key
    assert receipt.status == "queued"
    queued = outbox.list_pending()[0]["event"]
    assert queued["payload"]["lo03_event_id"] == event.event_id
