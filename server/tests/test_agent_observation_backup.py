from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from app.agent_connectors.contracts import (
    AgentIdentity, AgentObservation, AgentSession, EvidenceStatus, ObservationKind,
)
from app.agent_connectors.sqlite_backup import (
    InboxBackupError, create_inbox_backup, inventory_inbox_backups,
    restore_inbox_backup, verify_inbox_backup,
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


def test_online_backup_captures_uncheckpointed_committed_wal_transaction(tmp_path: Path):
    source = tmp_path / "wal-live.sqlite3"
    destination = tmp_path / "wal-live-backup.sqlite3"
    inbox = SQLiteObservationInbox(source)

    # Hold a read snapshot open so SQLite cannot checkpoint the writer's WAL
    # when the writer connection closes.
    reader = sqlite3.connect(source)
    try:
        reader.execute("BEGIN")
        reader.execute("SELECT COUNT(*) FROM observation_inbox").fetchone()

        inbox.put(connector_id="agent-a", observation=observation("wal-pending"))

        wal_path = Path(f"{source}-wal")
        assert wal_path.is_file()
        assert wal_path.stat().st_size > 0

        result = create_inbox_backup(source, destination)
        assert result["verified"] is True
        with sqlite3.connect(destination) as backup_db:
            assert backup_db.execute(
                "SELECT COUNT(*) FROM observation_inbox"
            ).fetchone()[0] == 1
            assert backup_db.execute(
                "SELECT observation_id FROM observation_inbox"
            ).fetchone()[0] == "wal-pending"
    finally:
        reader.rollback()
        reader.close()



def test_backup_inventory_reports_verified_and_invalid_files_without_mutation(tmp_path: Path):
    inventory_dir = tmp_path / "backups"
    inventory_dir.mkdir()
    source = tmp_path / "source.sqlite3"
    SQLiteObservationInbox(source)
    valid_backup = inventory_dir / "2026-12-11.sqlite3"
    create_inbox_backup(source, valid_backup)
    invalid_backup = inventory_dir / "broken.sqlite3"
    invalid_backup.write_bytes(b"not sqlite")
    unrelated = inventory_dir / "notes.txt"
    unrelated.write_text("leave unchanged", encoding="utf-8")

    before = {
        valid_backup.name: valid_backup.read_bytes(),
        invalid_backup.name: invalid_backup.read_bytes(),
        unrelated.name: unrelated.read_bytes(),
    }
    result = inventory_inbox_backups(inventory_dir)

    assert result["candidate_count"] == 2
    assert result["verified_count"] == 1
    assert result["invalid_count"] == 1
    assert [item["name"] for item in result["backups"]] == [
        "2026-12-11.sqlite3", "broken.sqlite3",
    ]
    assert result["backups"][0]["verified"] is True
    assert result["backups"][0]["observation_rows"] == 0
    assert result["backups"][1]["verified"] is False
    assert result["backups"][1]["error_type"] == "InboxBackupError"
    assert valid_backup.read_bytes() == before[valid_backup.name]
    assert invalid_backup.read_bytes() == before[invalid_backup.name]
    assert unrelated.read_bytes() == before[unrelated.name]


def test_backup_inventory_ignores_symlinks_and_rejects_missing_directory(tmp_path: Path):
    inventory_dir = tmp_path / "backups"
    inventory_dir.mkdir()
    source = tmp_path / "source.sqlite3"
    SQLiteObservationInbox(source)
    valid_backup = inventory_dir / "valid.sqlite3"
    create_inbox_backup(source, valid_backup)
    link = inventory_dir / "linked.sqlite3"
    try:
        link.symlink_to(valid_backup)
    except OSError:
        pytest.skip("symlinks are unavailable in this environment")

    result = inventory_inbox_backups(inventory_dir)
    assert result["candidate_count"] == 1
    assert [item["name"] for item in result["backups"]] == ["valid.sqlite3"]

    with pytest.raises(InboxBackupError, match="directory"):
        inventory_inbox_backups(tmp_path / "missing")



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


def test_failed_backup_removes_temporary_file(tmp_path: Path):
    source = tmp_path / "corrupt-source.sqlite3"
    destination = tmp_path / "backup.sqlite3"
    source.write_bytes(b"not a SQLite database")

    with pytest.raises(InboxBackupError, match="operation failed"):
        create_inbox_backup(source, destination)

    assert not destination.exists()
    assert list(tmp_path.glob(".backup.sqlite3.*.tmp")) == []


def test_restore_reconstructs_isolated_inbox_and_preserves_source_backup(tmp_path: Path):
    source = tmp_path / "source.sqlite3"
    backup = tmp_path / "backup.sqlite3"
    restored_path = tmp_path / "recovery" / "restored.sqlite3"
    restored_path.parent.mkdir()

    original = SQLiteObservationInbox(source)
    original.put(connector_id="agent-a", observation=observation("pending-1"))
    original.put(connector_id="agent-a", observation=observation("ack-1"))
    original.acknowledge(connector_id="agent-a", observation_ids=("ack-1",))
    original.put(connector_id="agent-a", observation=observation("conflict-1"))
    original.put(
        connector_id="agent-a",
        observation=observation("conflict-1", {"result": "different"}),
    )
    create_inbox_backup(source, backup)

    restored = restore_inbox_backup(backup, restored_path)

    assert restored["restored"] is True
    assert restored["integrity"] == "ok"
    assert restored["observation_rows"] == 3
    assert restored["conflict_rows"] == 1
    assert verify_inbox_backup(backup)["observation_rows"] == 3

    recovered_inbox = SQLiteObservationInbox(restored_path)
    pending = recovered_inbox.collect_pending(connector_id="agent-a")
    assert tuple(item.observation_id for item in pending) == ("pending-1", "conflict-1")
    assert recovered_inbox.get_stats(connector_id="agent-a") == {
        "pending": 2, "acknowledged": 1, "conflict": 1,
    }


def test_restore_never_overwrites_existing_destination(tmp_path: Path):
    source = tmp_path / "source.sqlite3"
    backup = tmp_path / "backup.sqlite3"
    destination = tmp_path / "existing.sqlite3"
    SQLiteObservationInbox(source)
    create_inbox_backup(source, backup)
    destination.write_bytes(b"preserve-me")

    with pytest.raises(FileExistsError, match="already exists"):
        restore_inbox_backup(backup, destination)
    assert destination.read_bytes() == b"preserve-me"


def test_restore_rejects_missing_destination_directory(tmp_path: Path):
    source = tmp_path / "source.sqlite3"
    backup = tmp_path / "backup.sqlite3"
    SQLiteObservationInbox(source)
    create_inbox_backup(source, backup)

    with pytest.raises(InboxBackupError, match="directory"):
        restore_inbox_backup(backup, tmp_path / "missing-dir" / "restored.sqlite3")


def test_restore_rejects_backup_as_its_own_destination(tmp_path: Path):
    source = tmp_path / "source.sqlite3"
    SQLiteObservationInbox(source)
    backup = tmp_path / "backup.sqlite3"
    create_inbox_backup(source, backup)

    with pytest.raises(ValueError, match="differ"):
        restore_inbox_backup(backup, backup)


def test_restore_rejects_corrupt_or_non_inbox_backup_without_output(tmp_path: Path):
    invalid_backup = tmp_path / "invalid.sqlite3"
    invalid_backup.write_bytes(b"not sqlite")
    destination = tmp_path / "restored.sqlite3"

    with pytest.raises(InboxBackupError):
        restore_inbox_backup(invalid_backup, destination)

    assert not destination.exists()
    assert list(tmp_path.glob(".restored.sqlite3.*.restore.tmp")) == []
