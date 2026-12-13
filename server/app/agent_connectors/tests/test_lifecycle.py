from __future__ import annotations

from app.agent_connectors import (
    AgentIdentity,
    ConnectorRegistry,
    EvidenceStatus,
    ObservationKind,
)
from app.agent_connectors.adapters.generic import GenericAgentConnector, GenericConnectorConfig
from app.agent_connectors.ledger_bridge import AgentEventLedgerBridge
from app.agent_connectors.lifecycle import ConnectorLifecycle
from app.agent_connectors.sqlite_sink import SQLiteActivityEventSink
from app.local_observer_outbox import SQLiteEventOutbox


def make_connector(connector_id="generic-a"):
    connector = GenericAgentConnector(GenericConnectorConfig(
        connector_id=connector_id,
        display_name="Generic test agent",
        source="test",
        agent=AgentIdentity(agent_id="agent-a", provider="test"),
        source_instance_id=f"instance-{connector_id}",
    ))
    connector.ingest({
        "observation_id": "observation-1",
        "kind": ObservationKind.TOOL_COMPLETED.value,
        "session_id": "session-1",
        "occurred_at": "2026-12-11T12:00:00Z",
        "evidence_status": EvidenceStatus.OBSERVED.value,
        "tool_name": "pytest",
        "result_status": "passed",
        "data": {"exit_code": 0},
    })
    return connector


def make_lifecycle(connector, tmp_path, sink=None):
    registry = ConnectorRegistry()
    registry.register(connector)
    outbox = SQLiteEventOutbox(tmp_path / "lifecycle-outbox.sqlite3")
    bridge = AgentEventLedgerBridge(
        sink=sink or SQLiteActivityEventSink(outbox=outbox)
    )
    return ConnectorLifecycle(registry, bridge, producer_id="ia-lab-test"), outbox


def test_lifecycle_persists_before_acknowledging(tmp_path):
    connector = make_connector()
    lifecycle, outbox = make_lifecycle(connector, tmp_path)

    result = lifecycle.poll_once()

    assert result["status"] == "completed"
    assert result["totals"] == {
        "collected": 1, "persisted": 1, "acknowledged": 1,
        "duplicates": 0, "conflicts": 0, "errors": 0,
    }
    assert connector.collect_pending() == ()
    assert len(outbox.list_pending()) == 1


def test_lifecycle_keeps_observation_pending_when_sink_fails(tmp_path):
    class FailingSink:
        def enqueue(self, **kwargs):
            raise OSError("simulated persistence failure")

    connector = make_connector()
    lifecycle, _ = make_lifecycle(connector, tmp_path, sink=FailingSink())

    result = lifecycle.poll_once()

    assert result["status"] == "completed_with_errors"
    assert result["totals"]["errors"] == 1
    assert len(connector.collect_pending()) == 1


def test_lifecycle_keeps_conflicting_observation_pending(tmp_path):
    class ConflictSink:
        def enqueue(self, **kwargs):
            return {"status": "conflict", "recorded": False}

    connector = make_connector()
    lifecycle, _ = make_lifecycle(connector, tmp_path, sink=ConflictSink())

    result = lifecycle.poll_once()

    assert result["status"] == "completed_with_errors"
    assert result["totals"]["conflicts"] == 1
    assert result["totals"]["acknowledged"] == 0
    assert len(connector.collect_pending()) == 1


def test_lifecycle_uses_non_destructive_collection_not_legacy_collect(tmp_path):
    connector = make_connector()
    lifecycle, _ = make_lifecycle(connector, tmp_path)

    # A poll must not call GenericAgentConnector.collect(), which drains the queue.
    lifecycle.poll_once()
    assert connector.collect_pending() == ()


def test_lifecycle_isolates_connector_health_exception(tmp_path):
    class BrokenConnector:
        connector_id = "broken"
        display_name = "Broken"
        capabilities = make_connector().capabilities

        def health(self):
            raise RuntimeError("health unavailable")

    registry = ConnectorRegistry()
    registry.register(BrokenConnector())
    outbox = SQLiteEventOutbox(tmp_path / "health-outbox.sqlite3")
    lifecycle = ConnectorLifecycle(
        registry,
        AgentEventLedgerBridge(SQLiteActivityEventSink(outbox=outbox)),
        producer_id="ia-lab-test",
    )
    result = lifecycle.poll_once()

    assert result["status"] == "completed_with_errors"
    assert result["totals"]["errors"] == 1


def test_lifecycle_retries_after_ack_failure_without_duplicate_persistence(tmp_path):
    class AckFailsOnce(GenericAgentConnector):
        def __init__(self, config):
            super().__init__(config)
            self.fail_ack = True

        def acknowledge(self, observation_ids):
            if self.fail_ack:
                self.fail_ack = False
                raise OSError("simulated acknowledgement failure")
            return super().acknowledge(observation_ids)

    connector = AckFailsOnce(GenericConnectorConfig(
        connector_id="ack-retry",
        display_name="Ack retry agent",
        source="test",
        agent=AgentIdentity(agent_id="agent-retry", provider="test"),
        source_instance_id="instance-retry",
    ))
    connector.ingest({
        "observation_id": "observation-retry",
        "kind": ObservationKind.AGENT_RESULT.value,
        "session_id": "session-retry",
        "occurred_at": "2026-12-11T12:00:00Z",
        "evidence_status": EvidenceStatus.OBSERVED.value,
        "result_status": "completed",
        "data": {"result": "ok"},
    })
    lifecycle, outbox = make_lifecycle(connector, tmp_path)

    first = lifecycle.poll_once()
    second = lifecycle.poll_once()

    assert first["totals"]["persisted"] == 1
    assert first["totals"]["acknowledged"] == 0
    assert first["totals"]["errors"] == 1
    assert second["totals"]["duplicates"] == 1
    assert second["totals"]["acknowledged"] == 1
    assert connector.collect_pending() == ()
    assert len(outbox.list_pending()) == 1



def test_unavailable_connector_is_counted_as_error(tmp_path):
    class UnavailableConnector:
        connector_id = "offline"
        display_name = "Offline"
        capabilities = make_connector().capabilities

        def health(self):
            return False

    registry = ConnectorRegistry()
    registry.register(UnavailableConnector())
    outbox = SQLiteEventOutbox(tmp_path / "offline-outbox.sqlite3")
    lifecycle = ConnectorLifecycle(
        registry,
        AgentEventLedgerBridge(SQLiteActivityEventSink(outbox=outbox)),
        producer_id="ia-lab-test",
    )

    result = lifecycle.poll_once()

    assert result["status"] == "completed_with_errors"
    assert result["totals"]["errors"] == 1
    assert result["connectors"][0]["status"] == "unavailable"
    assert result["connectors"][0]["diagnostics"] == [
        {"phase": "health", "error_type": "ConnectorUnavailable"}
    ]


def test_observation_diagnostic_identifies_phase_without_exposing_exception_message(tmp_path):
    class SecretFailingSink:
        def enqueue(self, **kwargs):
            raise RuntimeError("api_token=do-not-leak")

    connector = make_connector()
    lifecycle, _ = make_lifecycle(connector, tmp_path, sink=SecretFailingSink())

    result = lifecycle.poll_once()
    diagnostic = result["connectors"][0]["diagnostics"][0]

    assert diagnostic == {
        "phase": "persistence",
        "error_type": "RuntimeError",
        "observation_id": "observation-1",
    }
    assert "do-not-leak" not in repr(result)


def test_poll_cycles_are_serialized_to_prevent_duplicate_concurrent_ack(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    connector = make_connector()
    entered_sink = Event()
    second_started = Event()
    delegate = SQLiteActivityEventSink(
        outbox=SQLiteEventOutbox(tmp_path / "concurrent-outbox.sqlite3")
    )

    class BlockingSink:
        def enqueue(self, **kwargs):
            entered_sink.set()
            assert second_started.wait(timeout=2)
            return delegate.enqueue(**kwargs)

    lifecycle, _ = make_lifecycle(connector, tmp_path, sink=BlockingSink())

    with ThreadPoolExecutor(max_workers=2) as pool:
        first_future = pool.submit(lifecycle.poll_once)
        assert entered_sink.wait(timeout=2)

        def second_poll():
            second_started.set()
            return lifecycle.poll_once()

        second_future = pool.submit(second_poll)
        first = first_future.result(timeout=3)
        second = second_future.result(timeout=3)

    assert first["totals"]["acknowledged"] == 1
    assert first["totals"]["errors"] == 0
    assert second["totals"]["collected"] == 0
    assert second["totals"]["errors"] == 0
    assert connector.collect_pending() == ()
