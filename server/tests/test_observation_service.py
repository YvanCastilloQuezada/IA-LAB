import sqlite3
from types import SimpleNamespace

from app.agent_connectors.adapters.generic import (
    GenericAgentConnector,
    GenericConnectorConfig,
)
from app.agent_connectors.contracts import AgentIdentity
from app.agent_connectors.ledger_bridge import AgentEventLedgerBridge
from app.agent_connectors.registry import ConnectorRegistry
from app.agent_connectors.sqlite_sink import SQLiteActivityEventSink
from app.local_observer_outbox import SQLiteEventOutbox
from app.observation_service import ObservationService


def make_connector():
    connector = GenericAgentConnector(
        GenericConnectorConfig(
            connector_id="test-agent",
            display_name="Test Agent",
            source="integration-test",
            agent=AgentIdentity(
                agent_id="agent-1",
                provider="test",
                display_name="Integration Agent",
            ),
            source_instance_id="test-instance-1",
        )
    )
    return connector


def make_record(observation_id="obs-001", data=None):
    return {
        "observation_id": observation_id,
        "kind": "agent_result",
        "session_id": "session-001",
        "occurred_at": "2026-12-10T12:00:00+00:00",
        "evidence_status": "observed",
        "data": data if data is not None else {"result": "integration-ok"},
    }


def make_service(tmp_path, monkeypatch, bridge=None):
    db_path = tmp_path / "observation-ledger.sqlite3"
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(db_path))

    registry = ConnectorRegistry()
    connector = make_connector()
    registry.register(connector)

    outbox = SQLiteEventOutbox(tmp_path / "observation-outbox.sqlite3")
    if bridge is None:
        bridge = AgentEventLedgerBridge(
            sink=SQLiteActivityEventSink(outbox=outbox)
        )

    service = ObservationService(
        registry=registry,
        bridge=bridge,
        outbox=outbox,
        producer_id="ia-lab-integration-test",
    )
    return service, connector, db_path


def ledger_count(db_path):
    if not db_path.exists():
        return 0

    with sqlite3.connect(db_path) as connection:
        table = connection.execute(
            """
            SELECT 1
            FROM sqlite_master
            WHERE type = 'table'
              AND name = 'project_activity_events'
            """
        ).fetchone()

        if table is None:
            return 0

        row = connection.execute(
            "SELECT COUNT(*) FROM project_activity_events"
        ).fetchone()

    return row[0]


def test_service_records_and_replays_idempotently(tmp_path, monkeypatch):
    service, connector, db_path = make_service(tmp_path, monkeypatch)
    record = make_record()

    connector.ingest(record)
    first = service.collect_connector("test-agent")

    assert first["status"] == "completed"
    assert first["attempted_count"] == 1
    assert first["queued_count"] == 1
    assert first["duplicate_count"] == 0
    assert first["acknowledged_count"] == 1
    assert first["results"][0]["status"] == "queued"
    assert first["results"][0]["acknowledged"] is True
    assert connector.collect_pending() == ()
    assert len(service.outbox.list_pending()) == 1

    # Re-ingest the same logical observation after its first acknowledgement.
    connector.ingest(record)
    second = service.collect_connector("test-agent")

    assert second["status"] == "completed"
    assert second["queued_count"] == 0
    assert second["duplicate_count"] == 1
    assert second["acknowledged_count"] == 1
    assert second["results"][0]["status"] == "duplicate"
    assert second["results"][0]["acknowledged"] is True
    assert connector.collect_pending() == ()
    assert len(service.outbox.list_pending()) == 1

    assert (
        first["results"][0]["event_id"]
        == second["results"][0]["event_id"]
    )


def test_normalization_failure_preserves_pending_observation(
    tmp_path, monkeypatch
):
    service, connector, db_path = make_service(tmp_path, monkeypatch)

    connector.ingest(
        make_record(data={"large_payload": "x" * 20000})
    )

    result = service.collect_connector("test-agent")

    assert result["status"] == "failed"
    assert result["attempted_count"] == 1
    assert result["failed_count"] == 1
    assert result["acknowledged_count"] == 0
    assert result["results"][0]["status"] == "failed"
    assert result["results"][0]["acknowledged"] is False
    assert len(connector.collect_pending()) == 1
    assert len(service.outbox.list_pending()) == 0


def test_retry_after_acknowledgement_failure_becomes_duplicate(
    tmp_path, monkeypatch
):
    service, connector, db_path = make_service(tmp_path, monkeypatch)
    connector.ingest(make_record())

    original_acknowledge = connector.acknowledge
    monkeypatch.setattr(
        connector,
        "acknowledge",
        lambda observation_ids: 0,
    )

    first = service.collect_connector("test-agent")

    # Persistence succeeded, but the queue acknowledgement did not.
    assert first["status"] == "failed"
    assert first["failed_count"] == 1
    assert first["acknowledged_count"] == 0
    assert len(connector.collect_pending()) == 1
    assert len(service.outbox.list_pending()) == 1

    monkeypatch.setattr(
        connector,
        "acknowledge",
        original_acknowledge,
    )

    second = service.collect_connector("test-agent")

    assert second["status"] == "completed"
    assert second["queued_count"] == 0
    assert second["duplicate_count"] == 1
    assert second["acknowledged_count"] == 1
    assert connector.collect_pending() == ()
    assert len(service.outbox.list_pending()) == 1


def test_conflict_does_not_acknowledge_observation(tmp_path, monkeypatch):
    class ConflictBridge:
        def enqueue(self, event):
            return SimpleNamespace(
                event_id="existing-event-id",
                status="conflict",
            )

    service, connector, db_path = make_service(
        tmp_path,
        monkeypatch,
        bridge=ConflictBridge(),
    )
    connector.ingest(make_record())

    result = service.collect_connector("test-agent")

    assert result["status"] == "failed"
    assert result["conflict_count"] == 1
    assert result["failed_count"] == 0
    assert result["acknowledged_count"] == 0
    assert result["results"][0]["status"] == "conflict"
    assert result["results"][0]["acknowledged"] is False
    assert len(connector.collect_pending()) == 1
    assert len(service.outbox.list_pending()) == 0
