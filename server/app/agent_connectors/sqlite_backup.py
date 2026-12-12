"""Consistent, non-destructive backups for the LO-04 SQLite Observation Inbox."""
from __future__ import annotations

import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from typing import Any

_REQUIRED_TABLES = {"observation_inbox", "observation_inbox_conflicts"}


class InboxBackupError(RuntimeError):
    """Base error for Observation Inbox backup and verification."""


def verify_inbox_backup(path: str | Path) -> dict[str, Any]:
    """Verify SQLite integrity and the minimum LO-04 schema in a backup file."""
    backup_path = Path(path).expanduser().resolve()
    if not backup_path.is_file():
        raise InboxBackupError("backup file does not exist")
    try:
        with closing(sqlite3.connect(
            f"{backup_path.as_uri()}?mode=ro&immutable=1", uri=True
        )) as db:
            integrity = [row[0] for row in db.execute("PRAGMA integrity_check").fetchall()]
            if integrity != ["ok"]:
                raise InboxBackupError("backup failed SQLite integrity_check")
            tables = {
                row[0] for row in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            if not _REQUIRED_TABLES.issubset(tables):
                raise InboxBackupError("backup is missing required Observation Inbox tables")
            observations = int(
                db.execute("SELECT COUNT(*) FROM observation_inbox").fetchone()[0]
            )
            conflicts = int(
                db.execute("SELECT COUNT(*) FROM observation_inbox_conflicts").fetchone()[0]
            )
    except InboxBackupError:
        raise
    except sqlite3.Error as exc:
        raise InboxBackupError("backup could not be verified") from exc
    return {
        "verified": True,
        "integrity": "ok",
        "observation_rows": observations,
        "conflict_rows": conflicts,
        "backup_bytes": backup_path.stat().st_size,
    }



def inventory_inbox_backups(directory: str | Path) -> dict[str, Any]:
    """Return a read-only inventory of direct-child *.sqlite3 backup files.

    Symlinks and non-regular files are ignored. Invalid SQLite files are
    reported as invalid entries rather than aborting the inventory. No files
    are created, changed, moved, or deleted.
    """
    from datetime import datetime, timezone

    root = Path(directory).expanduser()
    if not root.exists() or not root.is_dir():
        raise InboxBackupError("backup inventory directory does not exist")

    entries: list[dict[str, Any]] = []
    candidates = sorted(
        (item for item in root.iterdir()
         if item.name.endswith(".sqlite3") and not item.is_symlink() and item.is_file()),
        key=lambda item: item.name.casefold(),
    )
    for candidate in candidates:
        stat = candidate.stat()
        modified_at = datetime.fromtimestamp(
            stat.st_mtime, tz=timezone.utc
        ).isoformat()
        try:
            verification = verify_inbox_backup(candidate)
            entries.append({
                "name": candidate.name,
                "verified": True,
                "modified_at": modified_at,
                **verification,
            })
        except (InboxBackupError, OSError) as exc:
            entries.append({
                "name": candidate.name,
                "verified": False,
                "modified_at": modified_at,
                "backup_bytes": stat.st_size,
                "error_type": type(exc).__name__,
            })

    verified_count = sum(1 for item in entries if item["verified"])
    return {
        "directory": str(root.resolve()),
        "candidate_count": len(entries),
        "verified_count": verified_count,
        "invalid_count": len(entries) - verified_count,
        "backups": entries,
    }


def create_inbox_backup(
    source_path: str | Path, destination_path: str | Path
) -> dict[str, Any]:
    """Create a consistent SQLite snapshot without overwriting an existing file.

    Uses SQLite's online backup API, which includes committed WAL content.
    The destination directory must already exist. This function does not
    restore, purge, checkpoint, or otherwise mutate the source database.
    """
    source = Path(source_path).expanduser().resolve()
    destination = Path(destination_path).expanduser().resolve()
    if source == destination:
        raise ValueError("backup destination must differ from source")
    if not source.is_file():
        raise InboxBackupError("source Observation Inbox database does not exist")
    if not destination.parent.is_dir():
        raise InboxBackupError("backup destination directory does not exist")
    if destination.exists():
        raise FileExistsError("backup destination already exists")

    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".tmp", dir=str(destination.parent)
    )
    os.close(fd)
    temporary = Path(temporary_name)
    try:
        try:
            with closing(sqlite3.connect(str(source), timeout=10.0)) as source_db:
                with closing(sqlite3.connect(str(temporary), timeout=10.0)) as backup_db:
                    source_db.backup(backup_db)
        except sqlite3.Error as exc:
            raise InboxBackupError("SQLite backup operation failed") from exc

        result = verify_inbox_backup(temporary)
        try:
            # Atomic and no-clobber: fails if another process created destination.
            os.link(temporary, destination)
        except FileExistsError:
            raise FileExistsError("backup destination already exists")
        except OSError as exc:
            raise InboxBackupError("verified backup could not be published") from exc
        return result
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


def restore_inbox_backup(
    backup_path: str | Path, destination_path: str | Path
) -> dict[str, Any]:
    """Restore a verified snapshot into a new isolated database file.

    The backup is never modified. The destination must not exist and its
    parent directory must already exist. This function does not perform a
    production cutover, alter application configuration, or delete records.
    """
    backup = Path(backup_path).expanduser().resolve()
    destination = Path(destination_path).expanduser().resolve()
    if backup == destination:
        raise ValueError("restore destination must differ from backup")
    source_verification = verify_inbox_backup(backup)
    if not destination.parent.is_dir():
        raise InboxBackupError("restore destination directory does not exist")
    if destination.exists():
        raise FileExistsError("restore destination already exists")

    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".restore.tmp",
        dir=str(destination.parent),
    )
    os.close(fd)
    temporary = Path(temporary_name)
    try:
        try:
            with closing(sqlite3.connect(
                f"{backup.as_uri()}?mode=ro&immutable=1", uri=True, timeout=10.0
            )) as source_db:
                with closing(sqlite3.connect(
                    str(temporary), timeout=10.0
                )) as restored_db:
                    source_db.backup(restored_db)
        except sqlite3.Error as exc:
            raise InboxBackupError("SQLite restore operation failed") from exc

        restored_verification = verify_inbox_backup(temporary)
        for key in ("observation_rows", "conflict_rows"):
            if restored_verification[key] != source_verification[key]:
                raise InboxBackupError("restored database row counts do not match backup")

        try:
            os.link(temporary, destination)
        except FileExistsError:
            raise FileExistsError("restore destination already exists")
        except OSError as exc:
            raise InboxBackupError("verified restore could not be published") from exc

        return {
            **restored_verification,
            "restored": True,
            "source_observation_rows": source_verification["observation_rows"],
            "source_conflict_rows": source_verification["conflict_rows"],
        }
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass



def plan_inbox_backup_retention(
    inventory: dict[str, Any],
    *,
    max_age_days: int,
    min_verified_restore_points: int,
    now: Any = None,
) -> dict[str, Any]:
    """Build a read-only review proposal; never delete or mutate backup files.

    Policy values are mandatory caller inputs. This function does not establish
    or recommend those values and does not authorize deletion.
    """
    from datetime import datetime, timedelta, timezone

    if isinstance(max_age_days, bool) or not isinstance(max_age_days, int) or max_age_days < 0:
        raise ValueError("max_age_days must be a non-negative integer")
    if (
        isinstance(min_verified_restore_points, bool)
        or not isinstance(min_verified_restore_points, int)
        or min_verified_restore_points < 1
    ):
        raise ValueError("min_verified_restore_points must be a positive integer")

    current_time = now if now is not None else datetime.now(timezone.utc)
    if not isinstance(current_time, datetime):
        raise ValueError("now must be a datetime")
    if current_time.tzinfo is None or current_time.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    current_time = current_time.astimezone(timezone.utc)

    backups = inventory.get("backups")
    if not isinstance(backups, list):
        raise ValueError("inventory must contain a backups list")

    verified: list[tuple[datetime, dict[str, Any]]] = []
    invalid_names: list[str] = []
    for item in backups:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str):
            raise ValueError("inventory contains an invalid backup entry")
        if item.get("verified") is not True:
            invalid_names.append(item["name"])
            continue
        try:
            modified_at = datetime.fromisoformat(item["modified_at"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("verified backup has an invalid modified_at timestamp") from exc
        if modified_at.tzinfo is None or modified_at.utcoffset() is None:
            raise ValueError("verified backup timestamp must be timezone-aware")
        verified.append((modified_at.astimezone(timezone.utc), item))

    verified.sort(key=lambda pair: (pair[0], pair[1]["name"]), reverse=True)
    protected_names = {
        item["name"] for _, item in verified[:min_verified_restore_points]
    }
    restore_point_shortfall = max(
        0, min_verified_restore_points - len(protected_names)
    )
    cutoff = current_time - timedelta(days=max_age_days)
    review_candidates = []
    for modified_at, item in verified:
        if item["name"] in protected_names or modified_at > cutoff:
            continue
        review_candidates.append({
            "name": item["name"],
            "modified_at": item["modified_at"],
            "backup_bytes": item.get("backup_bytes"),
            "review_reason": "older_than_configured_max_age",
            "deletion_authorized": False,
        })

    return {
        "generated_at": current_time.isoformat(),
        "max_age_days": max_age_days,
        "min_verified_restore_points": min_verified_restore_points,
        "verified_count": len(verified),
        "invalid_count": len(invalid_names),
        "protected_restore_points": sorted(protected_names),
        "minimum_restore_points_satisfied": restore_point_shortfall == 0,
        "restore_point_shortfall": restore_point_shortfall,
        "review_candidates": review_candidates,
        "invalid_backups_excluded": sorted(invalid_names),
        "deletion_performed": False,
        "deletion_authorized": False,
    }
