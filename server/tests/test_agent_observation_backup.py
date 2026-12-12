from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from app.agent_connectors.contracts import (
    AgentIdentity, AgentObservation, AgentSession, EvidenceStatus, ObservationKind,
)
from app.agent_connectors.sqlite_backup import (
    InboxBackupError, create_inbox_backup, verify_inbox_backup,
)
from app.agent_connectors.sqlite_inbox import SQLiteObservationInbox


def observation(observation_id="obs-1", data=None):
    agent = AgentIdentity(agent_id="agent-test", provider="test", display_name="Test")
    session = AgentSession(
        session_id="session-1", agent_id=agent.agent_id,
        source_instance_id="instance-1", started_at="2026-12-11T11:00:00Z",
    )
    return AgentObservation(
        observation_id=observation_id, kind=ObservationKind.AGENT_RESULT,
        agent=agent, session=session, occurred_at="2026-12-11T12:00:00Z",
        evidence_status=EvidenceStatus.REPORTED, source="test-adapter",
        data=data or {"result": "completed"},
    )


def test_online_backup_preserves_observations_and_conflict_history(tmp_path: Path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "backups" / "snapshot.sqlite3"
    destination.parent.mkdir()
    inbox = SQLiteObservationInbox(source)
    inbox.put(connector_id="agent-a", observation=observation())
    inbox.put(connector_id="agent-a", observation=observation(data={"result": "changed"}))
    inbox.acknowledge(connector_id="agent-a", observation_ids=("obs-1",))

    result = create_inbox_backup(source, destination)

    assert result["verified"] is True
    assert result["integrity"] == "ok"
    assert result["observation_rows"] == 1
    assert result["conflict_rows"] == 1
    assert verify_inbox_backup(destination)["verified"] is True

    # A backup is a snapshot; later source writes do not alter it.
    inbox.put(connector_id="agent-a", observation=observation("obs-2"))
    assert verify_inbox_backup(destination)["observation_rows"] == 1
    assert inbox.get_stats()["pending"] == 1


def test_online_backup_includes_committed_wal_content(tmp_path: Path):
    source = tmp_path / "wal-source.sqlite3"
    destination = tmp_path / "wal-backup.sqlite3"
    inbox = SQLiteObservationInbox(source)
    inbox.put(connector_id="agent-a", observation=observation())

    with sqlite3.connect(source) as db:
        assert db.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"

    result = create_inbox_backup(source, destination)
    assert result["verified"] is True
    with sqlite3.connect(destination) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("SELECT COUNT(*) FROM observation_inbox").fetchone()[0] == 1


def test_backup_never_overwrites_existing_destination(tmp_path: Path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "existing.sqlite3"
    SQLiteObservationInbox(source)
    destination.write_bytes(b"preserve-me")

    with pytest.raises(FileExistsError, match="already exists"):
        create_inbox_backup(source, destination)
    assert destination.read_bytes() == b"preserve-me"


def test_backup_rejects_same_source_and_destination(tmp_path: Path):
    source = tmp_path / "source.sqlite3"
    SQLiteObservationInbox(source)
    with pytest.raises(ValueError, match="differ"):
        create_inbox_backup(source, source)


def test_backup_rejects_missing_source_and_missing_destination_directory(tmp_path: Path):
    with pytest.raises(InboxBackupError, match="does not exist"):
        create_inbox_backup(tmp_path / "missing.sqlite3", tmp_path / "backup.sqlite3")

    source = tmp_path / "source.sqlite3"
    SQLiteObservationInbox(source)
    with pytest.raises(InboxBackupError, match="directory"):
        create_inbox_backup(source, tmp_path / "missing-dir" / "backup.sqlite3")


def test_verification_rejects_non_inbox_sqlite_database(tmp_path: Path):
    invalid = tmp_path / "not-inbox.sqlite3"
    with sqlite3.connect(invalid) as db:
        db.execute("CREATE TABLE unrelated (id INTEGER PRIMARY KEY)")
    with pytest.raises(InboxBackupError, match="missing required"):
        verify_inbox_backup(invalid)


def test_failed_backup_removes_temporary_file(tmp_path: Path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "backup.sqlite3"
    SQLiteObservationInbox(source)

    def fail_backup(self, target, pages=0, progress=None, name="main"):
        raise sqlite3.OperationalError("simulated backup failure")

    monkeypatch.setattr(sqlite3.Connection, "backup", fail_backup)
    with pytest.raises(InboxBackupError, match="operation failed"):
        create_inbox_backup(source, destination)

    assert not destination.exists()
    assert list(tmp_path.glob(".backup.sqlite3.*.tmp")) == []
