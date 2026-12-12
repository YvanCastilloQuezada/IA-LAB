from __future__ import annotations

from pathlib import Path
import multiprocessing


import pytest

from app.agent_connectors.contracts import (
    AgentIdentity, AgentObservation, AgentSession, EvidenceStatus, ObservationKind,
)
from app.agent_connectors.sqlite_inbox import InboxCapacityExceeded, SQLiteObservationInbox


def make_observation(*, observation_id: str = "obs-1", data=None, occurred_at="2026-12-11T12:00:00Z"):
    agent = AgentIdentity(agent_id="agent-test", provider="test", display_name="Test Agent")
    session = AgentSession(
        session_id="session-1", agent_id=agent.agent_id,
        source_instance_id="instance-1", started_at="2026-12-11T11:00:00Z",
    )
    return AgentObservation(
        observation_id=observation_id, kind=ObservationKind.AGENT_RESULT,
        agent=agent, session=session, occurred_at=occurred_at,
        evidence_status=EvidenceStatus.REPORTED, source="test-adapter",
        data=data or {"result": "completed"},
    )



def _concurrent_inbox_put(db_path: str, barrier, ready, results) -> None:
    # Each worker owns a separate process and SQLite connection.
    inbox = SQLiteObservationInbox(db_path)
    ready.put(True)
    barrier.wait(timeout=15)
    receipt = inbox.put(connector_id="concurrent-agent", observation=make_observation())
    results.put(receipt.status)


def test_inbox_persists_across_reopen_and_returns_identical_duplicate(tmp_path: Path):
    path = tmp_path / "inbox.sqlite3"
    first = SQLiteObservationInbox(path)
    observation = make_observation()
    accepted = first.put(connector_id="connector-a", observation=observation)
    reopened = SQLiteObservationInbox(path)
    duplicate = reopened.put(connector_id="connector-a", observation=observation)

    assert accepted.status == "accepted"
    assert duplicate.status == "duplicate"
    restored = reopened.collect_pending(connector_id="connector-a")
    assert restored == (observation,)
    assert reopened.get_stats(connector_id="connector-a") == {
        "pending": 1, "acknowledged": 0, "conflict": 0,
    }


def test_reused_identity_with_changed_content_is_conflict_without_overwrite(tmp_path: Path):
    inbox = SQLiteObservationInbox(tmp_path / "inbox.sqlite3")
    original = make_observation()
    changed = make_observation(data={"result": "different"})
    assert inbox.put(connector_id="connector-a", observation=original).status == "accepted"
    receipt = inbox.put(connector_id="connector-a", observation=changed)

    assert receipt.status == "conflict"
    assert inbox.collect_pending(connector_id="connector-a") == (original,)
    assert inbox.get_stats(connector_id="connector-a")["conflict"] == 1


def test_connector_namespaces_are_isolated(tmp_path: Path):
    inbox = SQLiteObservationInbox(tmp_path / "inbox.sqlite3")
    observation = make_observation()
    assert inbox.put(connector_id="connector-a", observation=observation).status == "accepted"
    assert inbox.put(connector_id="connector-b", observation=observation).status == "accepted"
    assert len(inbox.collect_pending(connector_id="connector-a")) == 1
    assert len(inbox.collect_pending(connector_id="connector-b")) == 1


def test_acknowledgement_is_idempotent_and_scoped(tmp_path: Path):
    inbox = SQLiteObservationInbox(tmp_path / "inbox.sqlite3")
    inbox.put(connector_id="connector-a", observation=make_observation())
    assert inbox.acknowledge(connector_id="connector-b", observation_ids=("obs-1",)) == 0
    assert inbox.acknowledge(connector_id="connector-a", observation_ids=("obs-1",)) == 1
    assert inbox.acknowledge(connector_id="connector-a", observation_ids=("obs-1",)) == 0
    assert inbox.collect_pending(connector_id="connector-a") == ()
    assert inbox.get_stats(connector_id="connector-a")["acknowledged"] == 1


def test_sensitive_evidence_is_redacted_before_durable_storage(tmp_path: Path):
    inbox = SQLiteObservationInbox(tmp_path / "inbox.sqlite3")
    observation = make_observation(data={
        "result": "ok", "api_token": "do-not-store-this",
    })
    inbox.put(connector_id="connector-a", observation=observation)
    restored = inbox.collect_pending(connector_id="connector-a")[0]
    assert restored.data["api_token"] == "[REDACTED]"
    assert "do-not-store-this" not in str(restored.to_dict())


def test_invalid_limits_and_oversized_evidence_fail_closed(tmp_path: Path):
    inbox = SQLiteObservationInbox(tmp_path / "inbox.sqlite3")
    with pytest.raises(ValueError):
        inbox.collect_pending(connector_id="connector-a", limit=0)
    oversized = make_observation(data={"large": "x" * 17000})
    with pytest.raises(ValueError):
        inbox.put(connector_id="connector-a", observation=oversized)


def test_database_path_cannot_alias_memory_or_outbox(tmp_path: Path, monkeypatch):
    shared = tmp_path / "shared.sqlite3"
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(shared))
    with pytest.raises(ValueError, match="separate"):
        SQLiteObservationInbox(shared)







def test_environment_configuration_applies_global_and_connector_limits(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("IA_LAB_OBSERVATION_INBOX_DB", str(tmp_path / "env-inbox.sqlite3"))
    monkeypatch.setenv("IA_LAB_OBSERVATION_INBOX_MAX_PENDING_GLOBAL", "8")
    monkeypatch.setenv("IA_LAB_OBSERVATION_INBOX_MAX_PENDING_PER_CONNECTOR", "3")
    monkeypatch.setenv("IA_LAB_OBSERVATION_INBOX_BUSY_TIMEOUT_MS", "2500")

    inbox = SQLiteObservationInbox.from_environment()

    assert inbox.max_pending_global == 8
    assert inbox.max_pending_per_connector == 3
    assert inbox.busy_timeout_ms == 2500


def test_environment_configuration_rejects_invalid_per_connector_limit_and_timeout(
    tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("IA_LAB_OBSERVATION_INBOX_DB", str(tmp_path / "invalid-options.sqlite3"))
    monkeypatch.setenv("IA_LAB_OBSERVATION_INBOX_MAX_PENDING_PER_CONNECTOR", "0")
    with pytest.raises(ValueError, match="IA_LAB_OBSERVATION_INBOX_MAX_PENDING_PER_CONNECTOR"):
        SQLiteObservationInbox.from_environment()

    monkeypatch.delenv("IA_LAB_OBSERVATION_INBOX_MAX_PENDING_PER_CONNECTOR")
    monkeypatch.setenv("IA_LAB_OBSERVATION_INBOX_BUSY_TIMEOUT_MS", "30001")
    with pytest.raises(ValueError, match="busy_timeout_ms"):
        SQLiteObservationInbox.from_environment()


def test_environment_configuration_fails_closed_on_invalid_limits(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("IA_LAB_OBSERVATION_INBOX_DB", str(tmp_path / "invalid-env.sqlite3"))
    monkeypatch.setenv("IA_LAB_OBSERVATION_INBOX_MAX_PENDING_GLOBAL", "not-a-number")

    with pytest.raises(ValueError, match="IA_LAB_OBSERVATION_INBOX_MAX_PENDING_GLOBAL"):
        SQLiteObservationInbox.from_environment()


def test_environment_configuration_preserves_unlimited_defaults(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("IA_LAB_OBSERVATION_INBOX_DB", str(tmp_path / "default-env.sqlite3"))
    for name in (
        "IA_LAB_OBSERVATION_INBOX_MAX_PENDING_GLOBAL",
        "IA_LAB_OBSERVATION_INBOX_MAX_PENDING_PER_CONNECTOR",
        "IA_LAB_OBSERVATION_INBOX_BUSY_TIMEOUT_MS",
    ):
        monkeypatch.delenv(name, raising=False)

    inbox = SQLiteObservationInbox.from_environment()

    assert inbox.max_pending_global is None
    assert inbox.max_pending_per_connector is None
    assert inbox._busy_timeout_ms == 10_000


def test_configured_capacity_rejects_new_pending_but_allows_duplicate_and_conflict(tmp_path: Path):
    inbox = SQLiteObservationInbox(
        tmp_path / "inbox.sqlite3",
        max_pending_global=2,
        max_pending_per_connector=1,
    )
    original = make_observation(observation_id="obs-1")
    assert inbox.put(connector_id="connector-a", observation=original).status == "accepted"
    assert inbox.put(connector_id="connector-a", observation=original).status == "duplicate"

    changed = make_observation(observation_id="obs-1", data={"result": "changed"})
    assert inbox.put(connector_id="connector-a", observation=changed).status == "conflict"

    with pytest.raises(InboxCapacityExceeded) as caught:
        inbox.put(
            connector_id="connector-a",
            observation=make_observation(observation_id="obs-2"),
        )
    assert caught.value.scope == "connector-a"
    assert caught.value.limit == 1
    assert caught.value.pending == 1
    assert inbox.get_stats(connector_id="connector-a") == {
        "pending": 1, "acknowledged": 0, "conflict": 1,
    }

    # Acknowledgement releases pending capacity; historical records remain.
    assert inbox.acknowledge(connector_id="connector-a", observation_ids=("obs-1",)) == 1
    assert inbox.put(
        connector_id="connector-a",
        observation=make_observation(observation_id="obs-3"),
    ).status == "accepted"


def test_global_capacity_is_enforced_across_connectors(tmp_path: Path):
    inbox = SQLiteObservationInbox(tmp_path / "inbox.sqlite3", max_pending_global=1)
    assert inbox.put(connector_id="connector-a", observation=make_observation()).status == "accepted"
    with pytest.raises(InboxCapacityExceeded) as caught:
        inbox.put(
            connector_id="connector-b",
            observation=make_observation(observation_id="obs-2"),
        )
    assert caught.value.scope == "global"
    assert inbox.get_stats()["pending"] == 1


def test_capacity_configuration_rejects_invalid_values(tmp_path: Path):
    for field in ("max_pending_global", "max_pending_per_connector"):
        for invalid in (0, -1, True, 1.5):
            with pytest.raises(ValueError, match=field):
                SQLiteObservationInbox(tmp_path / f"{field}-{invalid}.sqlite3", **{field: invalid})


def _concurrent_capacity_put(db_path: str, barrier, ready, results, observation_id: str) -> None:
    inbox = SQLiteObservationInbox(db_path, max_pending_per_connector=1)
    ready.put(True)
    barrier.wait(timeout=15)
    try:
        receipt = inbox.put(
            connector_id="shared-connector",
            observation=make_observation(observation_id=observation_id),
        )
        results.put(("accepted", receipt.status))
    except InboxCapacityExceeded:
        results.put(("rejected", "capacity"))


def test_concurrent_producers_cannot_exceed_connector_capacity(tmp_path: Path):
    path = str(tmp_path / "concurrent-capacity.sqlite3")
    # Initialize schema before workers race to acquire their write transactions.
    SQLiteObservationInbox(path, max_pending_per_connector=1)
    ctx = multiprocessing.get_context("spawn")
    barrier = ctx.Barrier(2)
    ready = ctx.Queue()
    results = ctx.Queue()
    workers = [
        ctx.Process(
            target=_concurrent_capacity_put,
            args=(path, barrier, ready, results, f"obs-{index}"),
        )
        for index in range(2)
    ]
    for worker in workers:
        worker.start()
    assert ready.get(timeout=15) is True
    assert ready.get(timeout=15) is True
    outcomes = [results.get(timeout=20), results.get(timeout=20)]
    for worker in workers:
        worker.join(timeout=20)
        assert worker.exitcode == 0
    assert sorted(outcome[0] for outcome in outcomes) == ["accepted", "rejected"]
    assert SQLiteObservationInbox(path).get_stats(connector_id="shared-connector")["pending"] == 1


def test_capacity_assessment_reports_remaining_and_full_without_mutation(tmp_path: Path):
    inbox = SQLiteObservationInbox(tmp_path / "inbox.sqlite3")
    first = make_observation(observation_id="obs-1")
    second = make_observation(observation_id="obs-2")
    inbox.put(connector_id="connector-a", observation=first)

    below = inbox.check_capacity(max_pending=2, connector_id="connector-a")
    assert below == {
        "scope": "connector-a",
        "pending": 1,
        "max_pending": 2,
        "remaining": 1,
        "at_capacity": False,
        "conflicts": 0,
    }

    inbox.put(connector_id="connector-a", observation=second)
    full = inbox.check_capacity(max_pending=2, connector_id="connector-a")
    assert full["pending"] == 2
    assert full["remaining"] == 0
    assert full["at_capacity"] is True
    assert inbox.get_stats(connector_id="connector-a")["pending"] == 2


def test_capacity_assessment_supports_global_scope_and_validates_limit(tmp_path: Path):
    inbox = SQLiteObservationInbox(tmp_path / "inbox.sqlite3")
    inbox.put(connector_id="connector-a", observation=make_observation())
    inbox.put(
        connector_id="connector-b",
        observation=make_observation(observation_id="obs-2"),
    )

    global_status = inbox.check_capacity(max_pending=3)
    assert global_status["scope"] is None
    assert global_status["pending"] == 2
    assert global_status["remaining"] == 1
    assert global_status["at_capacity"] is False

    for invalid in (0, -1, True, 1.5):
        with pytest.raises(ValueError, match="max_pending"):
            inbox.check_capacity(max_pending=invalid)


def test_storage_stats_report_queue_and_sqlite_file_metrics_without_mutation(tmp_path: Path):
    inbox_path = tmp_path / "inbox.sqlite3"
    inbox = SQLiteObservationInbox(inbox_path)
    original = make_observation()
    inbox.put(connector_id="connector-a", observation=original)
    inbox.put(
        connector_id="connector-a",
        observation=make_observation(data={"result": "changed"}),
    )
    before = inbox.get_stats(connector_id="connector-a")

    stats = inbox.get_storage_stats(connector_id="connector-a")

    assert stats["pending"] == 1
    assert stats["acknowledged"] == 0
    assert stats["conflicts"] == 1
    assert stats["database_bytes"] == inbox_path.stat().st_size
    assert stats["wal_bytes"] >= 0
    assert stats["page_count"] > 0
    assert stats["page_size"] > 0
    assert stats["allocated_page_bytes"] == stats["page_count"] * stats["page_size"]
    assert stats["reusable_page_bytes"] == stats["freelist_count"] * stats["page_size"]
    assert inbox.get_stats(connector_id="connector-a") == before
    assert inbox.collect_pending(connector_id="connector-a") == (original,)


def test_storage_stats_can_report_global_queue_counts(tmp_path: Path):
    inbox = SQLiteObservationInbox(tmp_path / "inbox.sqlite3")
    inbox.put(connector_id="connector-a", observation=make_observation())
    inbox.put(
        connector_id="connector-b",
        observation=make_observation(observation_id="obs-2"),
    )

    stats = inbox.get_storage_stats()

    assert stats["pending"] == 2
    assert stats["acknowledged"] == 0
    assert stats["conflicts"] == 0
    assert stats["database_bytes"] > 0


def test_sqlite_inbox_connector_durably_accepts_and_exposes_pending(tmp_path: Path):
    from app.agent_connectors.registry import ConnectorRegistry
    from app.agent_connectors.sqlite_inbox import SQLiteInboxConnector

    inbox = SQLiteObservationInbox(tmp_path / "inbox.sqlite3")
    connector = SQLiteInboxConnector(
        connector_id="durable-agent",
        display_name="Durable Agent",
        inbox=inbox,
    )
    registry = ConnectorRegistry()
    registry.register(connector)

    receipt = connector.ingest(make_observation())
    assert receipt.status == "accepted"
    assert registry.get("durable-agent") is connector
    assert connector.health() is True
    assert connector.collect_pending() == (make_observation(),)
    assert connector.acknowledge(("obs-1",)) == 1
    assert connector.collect_pending() == ()



def test_inbox_redacts_sensitive_paths_outside_data_before_storage(tmp_path: Path):
    import sqlite3

    path = tmp_path / "inbox.sqlite3"
    inbox = SQLiteObservationInbox(path)
    observation = make_observation()
    from dataclasses import replace
    unsafe = replace(
        observation,
        evidence_ref="/home/test/.ssh/id_ed25519",
        file_path="/home/test/project/.env.production",
    )
    inbox.put(connector_id="connector-a", observation=unsafe)

    with sqlite3.connect(path) as db:
        stored = db.execute(
            "SELECT observation_json FROM observation_inbox"
        ).fetchone()[0]
    assert "id_ed25519" not in stored
    assert ".env.production" not in stored
    restored = inbox.collect_pending(connector_id="connector-a")[0]
    assert restored.evidence_ref == "[REDACTED]"
    assert restored.file_path == "[REDACTED]"


def test_lifecycle_persists_to_outbox_before_acknowledging_inbox(tmp_path: Path):
    from app.agent_connectors.ledger_bridge import AgentEventLedgerBridge
    from app.agent_connectors.lifecycle import ConnectorLifecycle
    from app.agent_connectors.registry import ConnectorRegistry
    from app.agent_connectors.sqlite_inbox import SQLiteInboxConnector
    from app.agent_connectors.sqlite_sink import SQLiteActivityEventSink
    from app.local_observer_outbox import SQLiteEventOutbox

    inbox = SQLiteObservationInbox(tmp_path / "inbox.sqlite3")
    outbox = SQLiteEventOutbox(tmp_path / "outbox.sqlite3")
    connector = SQLiteInboxConnector(
        connector_id="durable-agent", display_name="Durable Agent", inbox=inbox,
    )
    connector.ingest(make_observation())
    registry = ConnectorRegistry()
    registry.register(connector)
    lifecycle = ConnectorLifecycle(
        registry,
        AgentEventLedgerBridge(SQLiteActivityEventSink(outbox)),
        producer_id="ia-lab-test",
    )

    result = lifecycle.poll_once()
    assert result["status"] == "completed"
    assert result["totals"]["persisted"] == 1
    assert result["totals"]["acknowledged"] == 1
    assert inbox.get_stats(connector_id="durable-agent")["pending"] == 0
    assert inbox.get_stats(connector_id="durable-agent")["acknowledged"] == 1
    pending = outbox.list_pending()
    assert len(pending) == 1
    assert pending[0]["status"] == "pending"


def test_lifecycle_keeps_inbox_pending_when_outbox_persistence_fails_then_retries(tmp_path: Path):
    from app.agent_connectors.ledger_bridge import AgentEventLedgerBridge
    from app.agent_connectors.lifecycle import ConnectorLifecycle
    from app.agent_connectors.registry import ConnectorRegistry
    from app.agent_connectors.sqlite_inbox import SQLiteInboxConnector

    class FailOnceSink:
        def __init__(self):
            self.calls = 0

        def enqueue(self, *, producer_id, idempotency_key, event):
            self.calls += 1
            if self.calls == 1:
                raise OSError("simulated temporary persistence failure")
            return {"status": "queued", "outbox_id": 1}

    inbox = SQLiteObservationInbox(tmp_path / "inbox.sqlite3")
    connector = SQLiteInboxConnector(
        connector_id="durable-agent", display_name="Durable Agent", inbox=inbox,
    )
    connector.ingest(make_observation())
    registry = ConnectorRegistry()
    registry.register(connector)
    sink = FailOnceSink()
    lifecycle = ConnectorLifecycle(
        registry, AgentEventLedgerBridge(sink), producer_id="ia-lab-test",
    )

    first = lifecycle.poll_once()
    assert first["status"] == "completed_with_errors"
    assert first["totals"]["acknowledged"] == 0
    assert inbox.get_stats(connector_id="durable-agent")["pending"] == 1

    second = lifecycle.poll_once()
    assert second["status"] == "completed"
    assert second["totals"]["persisted"] == 1
    assert second["totals"]["acknowledged"] == 1
    assert inbox.get_stats(connector_id="durable-agent")["pending"] == 0


def test_pending_inbox_observation_survives_connector_and_lifecycle_restart(tmp_path: Path):
    from app.agent_connectors.ledger_bridge import AgentEventLedgerBridge
    from app.agent_connectors.lifecycle import ConnectorLifecycle
    from app.agent_connectors.registry import ConnectorRegistry
    from app.agent_connectors.sqlite_inbox import SQLiteInboxConnector
    from app.agent_connectors.sqlite_sink import SQLiteActivityEventSink
    from app.local_observer_outbox import SQLiteEventOutbox

    inbox_path = tmp_path / "inbox.sqlite3"
    outbox = SQLiteEventOutbox(tmp_path / "outbox.sqlite3")
    first_inbox = SQLiteObservationInbox(inbox_path)
    first_connector = SQLiteInboxConnector(
        connector_id="durable-agent", display_name="Durable Agent", inbox=first_inbox,
    )
    first_connector.ingest(make_observation())

    # Simulate process reconstruction: new Inbox, connector, registry and lifecycle.
    restarted_inbox = SQLiteObservationInbox(inbox_path)
    restarted_connector = SQLiteInboxConnector(
        connector_id="durable-agent", display_name="Durable Agent", inbox=restarted_inbox,
    )
    registry = ConnectorRegistry()
    registry.register(restarted_connector)
    lifecycle = ConnectorLifecycle(
        registry,
        AgentEventLedgerBridge(SQLiteActivityEventSink(outbox)),
        producer_id="ia-lab-test",
    )

    result = lifecycle.poll_once()
    assert result["status"] == "completed"
    assert result["totals"]["acknowledged"] == 1
    assert restarted_inbox.get_stats(connector_id="durable-agent")["pending"] == 0
    assert len(outbox.list_pending()) == 1


def test_concurrent_processes_deduplicate_same_observation_atomically(tmp_path: Path):
    context = multiprocessing.get_context("spawn")
    path = tmp_path / "concurrent-inbox.sqlite3"
    SQLiteObservationInbox(path)  # Initialize schema before worker startup.
    barrier = context.Barrier(2)
    ready = context.Queue()
    results = context.Queue()
    workers = [
        context.Process(target=_concurrent_inbox_put, args=(str(path), barrier, ready, results))
        for _ in range(2)
    ]

    for worker in workers:
        worker.start()
    for _ in workers:
        assert ready.get(timeout=20) is True
    statuses = [results.get(timeout=20) for _ in workers]
    for worker in workers:
        worker.join(timeout=20)
        assert worker.exitcode == 0

    assert sorted(statuses) == ["accepted", "duplicate"]
    reopened = SQLiteObservationInbox(path)
    assert reopened.get_stats(connector_id="concurrent-agent")["pending"] == 1
    assert reopened.collect_pending(connector_id="concurrent-agent") == (make_observation(),)



def test_inbox_busy_timeout_is_bounded_and_write_can_retry(tmp_path: Path):
    import sqlite3
    import time

    path = tmp_path / "locked-inbox.sqlite3"
    inbox = SQLiteObservationInbox(path, busy_timeout_ms=100)
    blocker = sqlite3.connect(path, isolation_level=None)
    blocker.execute("BEGIN IMMEDIATE")
    started = time.monotonic()
    try:
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            inbox.put(connector_id="connector-a", observation=make_observation())
    finally:
        blocker.rollback()
        blocker.close()
    elapsed = time.monotonic() - started

    assert 0.07 <= elapsed < 2.0
    assert inbox.get_stats(connector_id="connector-a")["pending"] == 0
    assert inbox.put(connector_id="connector-a", observation=make_observation()).status == "accepted"


def test_inbox_rejects_invalid_busy_timeout(tmp_path: Path):
    for value in (0, -1, 30_001, True, 1.5):
        with pytest.raises(ValueError, match="busy_timeout_ms"):
            SQLiteObservationInbox(tmp_path / f"invalid-{value}.sqlite3", busy_timeout_ms=value)



def test_inbox_fails_closed_when_sqlite_rejects_durable_insert(tmp_path: Path):
    import sqlite3

    path = tmp_path / "inbox.sqlite3"
    inbox = SQLiteObservationInbox(path)
    with sqlite3.connect(path) as db:
        db.execute("""
            CREATE TRIGGER reject_inbox_insert
            BEFORE INSERT ON observation_inbox
            BEGIN
                SELECT RAISE(ABORT, 'simulated storage write rejection');
            END
        """)

    with pytest.raises(sqlite3.IntegrityError):
        inbox.put(connector_id="connector-a", observation=make_observation())

    assert inbox.get_stats(connector_id="connector-a")["pending"] == 0


def test_corrupt_durable_observation_fails_closed_on_collection(tmp_path: Path):
    import sqlite3
    import hashlib
    import json

    path = tmp_path / "inbox.sqlite3"
    inbox = SQLiteObservationInbox(path)
    inbox.put(connector_id="connector-a", observation=make_observation())
    corrupt = "{not-valid-json"
    digest = hashlib.sha256(corrupt.encode("utf-8")).hexdigest()
    with sqlite3.connect(path) as db:
        db.execute(
            "UPDATE observation_inbox SET observation_json=?, canonical_sha256=? WHERE connector_id=?",
            (corrupt, digest, "connector-a"),
        )

    from app.agent_connectors.sqlite_inbox import ObservationInboxError
    with pytest.raises(ObservationInboxError, match="corrupt"):
        inbox.collect_pending(connector_id="connector-a")
    assert inbox.get_stats(connector_id="connector-a")["pending"] == 1

