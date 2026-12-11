from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from app.local_observer import ObserverError, persist_observer_scan, scan_worktree


def git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def create_repo(path: Path) -> Path:
    path.mkdir()
    git(path, "init")
    git(path, "config", "user.email", "observer-test@example.invalid")
    git(path, "config", "user.name", "Observer Test")
    (path / "base.txt").write_text("base content\n")
    git(path, "add", "base.txt")
    git(path, "commit", "-m", "initial")
    return path


def scan(root: Path) -> dict:
    return scan_worktree(
        root,
        producer_id="observer-test",
        source_instance_id="pytest-instance",
    )


def test_clean_repository_has_no_events(tmp_path):
    root = create_repo(tmp_path / "repo")

    result = scan(root)

    assert result["read_only"] is True
    assert result["events_count"] == 0
    assert result["excluded_count"] == 0


def test_untracked_file_is_detected_without_content(tmp_path):
    root = create_repo(tmp_path / "repo")
    (root / "new.txt").write_text("private file content\n")

    result = scan(root)

    assert result["events_count"] == 1
    event = result["events"][0]
    assert event["file_path"] == "new.txt"
    assert event["change_kind"] == "added"
    assert event["before_sha256"] is None
    assert event["after_sha256"]
    assert "private file content" not in str(event)


def test_unstaged_modification_has_head_and_worktree_hashes(tmp_path):
    root = create_repo(tmp_path / "repo")
    (root / "base.txt").write_text("changed content\n")

    result = scan(root)
    event = result["events"][0]

    assert event["change_kind"] == "modified"
    assert event["payload"]["staged"] is False
    assert event["payload"]["unstaged"] is True
    assert event["before_sha256"] != event["after_sha256"]


def test_staged_modification_is_detected(tmp_path):
    root = create_repo(tmp_path / "repo")
    (root / "base.txt").write_text("staged content\n")
    git(root, "add", "base.txt")

    result = scan(root)
    event = result["events"][0]

    assert event["payload"]["staged"] is True
    assert event["payload"]["unstaged"] is False
    assert event["payload"]["index_sha256"] == event["after_sha256"]


def test_staged_and_unstaged_changes_are_both_preserved(tmp_path):
    root = create_repo(tmp_path / "repo")
    (root / "base.txt").write_text("staged version\n")
    git(root, "add", "base.txt")
    (root / "base.txt").write_text("working version\n")

    result = scan(root)
    event = result["events"][0]

    assert event["payload"]["staged"] is True
    assert event["payload"]["unstaged"] is True
    assert event["payload"]["index_sha256"] != event["after_sha256"]


def test_deleted_file_is_detected(tmp_path):
    root = create_repo(tmp_path / "repo")
    (root / "base.txt").unlink()

    result = scan(root)
    event = result["events"][0]

    assert event["change_kind"] == "deleted"
    assert event["before_sha256"]
    assert event["after_sha256"] is None


def test_renamed_file_preserves_original_path(tmp_path):
    root = create_repo(tmp_path / "repo")
    git(root, "mv", "base.txt", "renamed.txt")

    result = scan(root)
    event = result["events"][0]

    assert event["change_kind"] == "renamed"
    assert event["file_path"] == "renamed.txt"
    assert event["payload"]["original_path"] == "base.txt"


def test_tokenizer_assets_are_not_misclassified_as_secrets(tmp_path):
    root = create_repo(tmp_path / "repo")
    (root / "tokenizer.json").write_text('{"version":"1"}\\n')
    (root / "models" ).mkdir()
    (root / "models" / "tokenizer_config.json").write_text('{"model_max_length":8192}\\n')

    result = scan(root)

    assert result["events_count"] == 2
    assert result["excluded_count"] == 0
    assert {event["file_path"] for event in result["events"]} == {
        "tokenizer.json",
        "models/tokenizer_config.json",
    }


def test_sensitive_paths_are_excluded_before_hashing(tmp_path):
    root = create_repo(tmp_path / "repo")
    (root / ".env").write_text("API_TOKEN=secret-value\n")
    (root / "private-key.pem").write_text("private material\n")

    result = scan(root)

    assert result["events_count"] == 0
    assert result["excluded_count"] == 2
    assert all(item["reason"] == "sensitive_path" for item in result["excluded"])


def test_idempotency_key_is_stable_for_same_state(tmp_path):
    root = create_repo(tmp_path / "repo")
    (root / "new.txt").write_text("same content\n")

    first = scan(root)
    second = scan(root)

    assert first["events"][0]["idempotency_key"] == second["events"][0]["idempotency_key"]


def test_different_content_produces_different_idempotency_key(tmp_path):
    root = create_repo(tmp_path / "repo")
    file_path = root / "new.txt"
    file_path.write_text("version one\n")
    first = scan(root)

    file_path.write_text("version two\n")
    second = scan(root)

    assert first["events"][0]["idempotency_key"] != second["events"][0]["idempotency_key"]


def test_rejects_non_repository(tmp_path):
    with pytest.raises(ObserverError):
        scan_worktree(
            tmp_path,
            producer_id="observer-test",
            source_instance_id="pytest-instance",
        )


def test_requires_producer_identity(tmp_path):
    root = create_repo(tmp_path / "repo")

    with pytest.raises(ValueError):
        scan_worktree(
            root,
            producer_id="",
            source_instance_id="pytest-instance",
        )


def test_every_event_is_valid_activity_event_v2(tmp_path):
    import json

    from app.project_memory import (
        ActivityEventInput,
        MAX_ACTIVITY_EVENT_BYTES,
        activity_event_canonical_json,
    )

    root = create_repo(tmp_path / "repo")
    (root / "new.txt").write_text("content for ledger\n")

    result = scan(root)

    assert result["events_count"] == 1

    for raw_event in result["events"]:
        event = ActivityEventInput.model_validate(raw_event)
        assert event.schema_version == 2
        assert event.producer_id == "observer-test"
        assert event.source_instance_id == "pytest-instance"
        assert event.idempotency_key

        canonical = activity_event_canonical_json(event)
        assert len(canonical.encode("utf-8")) <= MAX_ACTIVITY_EVENT_BYTES

        # El evento no debe contener el contenido del archivo.
        assert "content for ledger" not in canonical


def test_filename_with_spaces_newline_and_unicode_is_preserved(tmp_path):
    root = create_repo(tmp_path / "repo")
    filename = "archivo con espacios\nsegunda línea ñ.txt"
    (root / filename).write_text("contenido\n", encoding="utf-8")

    result = scan(root)

    assert result["events_count"] == 1
    assert result["events"][0]["file_path"] == filename
    assert result["events"][0]["after_sha256"]


def test_symlink_is_hashed_as_link_target_without_following_it(tmp_path):
    import hashlib
    import os

    root = create_repo(tmp_path / "repo")
    outside = tmp_path / "outside-secret.txt"
    outside.write_text("must never be read\n")

    link = root / "external-link"
    os.symlink(str(outside), link)

    result = scan(root)

    assert result["events_count"] == 1
    event = result["events"][0]

    expected = hashlib.sha256(os.fsencode(os.readlink(link))).hexdigest()

    assert event["file_path"] == "external-link"
    assert event["after_sha256"] == expected
    assert "must never be read" not in str(event)


def test_repository_without_commits_fails_with_controlled_observer_error(tmp_path):
    root = tmp_path / "empty-repo"
    root.mkdir()
    git(root, "init")

    with pytest.raises(ObserverError):
        scan_worktree(
            root,
            producer_id="observer-test",
            source_instance_id="pytest-instance",
        )


def test_intermediate_symlink_cannot_escape_repository(tmp_path):
    import os

    root = create_repo(tmp_path / "repo")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "payload.txt").write_text("external payload\\n")

    os.symlink(outside, root / "external-dir")

    # La ruta no contiene nombres sensibles: debe alcanzar O_NOFOLLOW.
    oid = git(root, "hash-object", "-w", str(outside / "payload.txt")).strip()
    git(
        root,
        "update-index",
        "--add",
        "--cacheinfo",
        f"100644,{oid},external-dir/payload.txt",
    )

    with pytest.raises(ObserverError):
        scan(root)




def test_large_file_hash_is_correct(tmp_path):
    import hashlib

    root = create_repo(tmp_path / "repo")
    content = b"0123456789abcdef" * (1024 * 1024 // 16 + 1)
    target = root / "large.bin"
    target.write_bytes(content)

    result = scan(root)
    event = next(item for item in result["events"] if item["file_path"] == "large.bin")

    assert event["after_sha256"] == hashlib.sha256(content).hexdigest()


def test_event_rejects_path_over_ledger_limit(tmp_path):
    root = create_repo(tmp_path / "repo")
    # Construye una ruta total larga con componentes individuales válidos.
    parts = [("d" + str(i)) + ("a" * 238) for i in range(9)]
    parent = root

    for part in parts:
        parent = parent / part
        parent.mkdir()

    target = parent / "file.txt"
    target.write_text("x")
    relative_path = target.relative_to(root).as_posix()

    assert len(relative_path) > 2000

    with pytest.raises(ObserverError):
        scan(root)


def test_persist_observer_scan_records_and_replays_idempotently(
    tmp_path, monkeypatch
):
    root = create_repo(tmp_path / "repo")
    (root / "new.txt").write_text("ledger content\\n")

    monkeypatch.setenv(
        "IA_LAB_MEMORY_DB",
        str(tmp_path / "project_memory.sqlite3"),
    )

    first = persist_observer_scan(
        root,
        producer_id="observer-test",
        source_instance_id="pytest-instance",
    )

    assert first["read_only"] is True
    assert first["events_count"] == 1
    assert first["persistence"]["status"] == "completed"
    assert first["persistence"]["recorded_count"] == 1
    assert first["persistence"]["duplicate_count"] == 0
    assert len(first["persistence"]["receipts"]) == 1
    assert first["persistence"]["receipts"][0]["recorded"] is True

    second = persist_observer_scan(
        root,
        producer_id="observer-test",
        source_instance_id="pytest-instance",
    )

    assert second["events_count"] == 1
    assert second["persistence"]["status"] == "completed"
    assert second["persistence"]["recorded_count"] == 0
    assert second["persistence"]["duplicate_count"] == 1
    assert second["persistence"]["receipts"][0]["duplicate"] is True


def test_persist_observer_scan_reports_failure_without_claiming_success(
    tmp_path, monkeypatch
):
    import app.local_observer as observer

    root = create_repo(tmp_path / "repo")
    (root / "new.txt").write_text("ledger content\\n")

    monkeypatch.setenv(
        "IA_LAB_MEMORY_DB",
        str(tmp_path / "project_memory.sqlite3"),
    )

    def fail_persistence(event):
        raise RuntimeError("simulated ledger failure")

    monkeypatch.setattr(observer, "persist_activity_event", fail_persistence)

    result = persist_observer_scan(
        root,
        producer_id="observer-test",
        source_instance_id="pytest-instance",
    )

    assert result["events_count"] == 1
    assert result["persistence"]["status"] == "failed"
    assert result["persistence"]["completed_count"] == 0
    assert result["persistence"]["recorded_count"] == 0
    assert result["persistence"]["failed_event_index"] == 0
    assert result["persistence"]["error_type"] == "RuntimeError"
