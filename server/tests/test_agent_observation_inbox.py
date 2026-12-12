from __future__ import annotations

from pathlib import Path

import pytest

from app.agent_connectors.contracts import (
    AgentIdentity, AgentObservation, AgentSession, EvidenceStatus, ObservationKind,
)
from app.agent_connectors.sqlite_inbox import SQLiteObservationInbox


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
