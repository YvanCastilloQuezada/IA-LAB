"""SQLite-backed durable LO-04 observation inbox.

Raw observations are sanitized and committed here before lifecycle processing.
This database is intentionally separate from Project Memory and the Event Outbox.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from .base import AgentConnector, ConnectorCapabilities
from .contracts import AgentIdentity, AgentObservation, AgentSession, EvidenceStatus, ObservationKind
from .evidence import sanitize_evidence
from .inbox import ObservationInboxReceipt

MAX_OBSERVATION_BYTES = 64 * 1024
MAX_EVIDENCE_BYTES = 16 * 1024
MAX_BATCH_SIZE = 1000
_BUSY_TIMEOUT_MS = 10_000


class ObservationInboxError(RuntimeError):
    """Base error for durable observation inbox operations."""


class InboxCapacityExceeded(ObservationInboxError):
    """A configured pending-observation admission limit has been reached."""

    def __init__(self, *, scope: str, limit: int, pending: int) -> None:
        self.scope = scope
        self.limit = limit
        self.pending = pending
        super().__init__(
            f"observation inbox capacity reached for {scope}: "
            f"{pending} pending, limit {limit}"
        )


def _validate_capacity_limit(value: int | None, name: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be a positive integer or None")
    return value


def _canonical(value: Any) -> str:
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("observation must contain finite JSON-compatible values") from exc


def _validate_text(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError(f"{name} must be a non-empty string without outer whitespace")
    return value


def _observation_from_dict(value: dict[str, Any]) -> AgentObservation:
    if not isinstance(value, dict):
        raise ObservationInboxError("stored observation must be an object")
    try:
        return AgentObservation(
            observation_id=value["observation_id"],
            kind=ObservationKind(value["kind"]),
            agent=AgentIdentity(**value["agent"]),
            session=AgentSession(**value["session"]),
            occurred_at=value["occurred_at"],
            evidence_status=EvidenceStatus(value["evidence_status"]),
            source=value["source"],
            **{key: value.get(key) for key in (
                "instruction_id", "tool_name", "operation", "result_status", "evidence_ref",
                "work_item_id", "correlation_id", "parent_event_id", "tool_invocation_id",
                "runtime_id", "model_id", "process_pid", "gpu_uuid", "repository", "branch",
                "git_head", "file_path", "change_kind", "before_sha256", "after_sha256"
            )},
            data=value.get("data", {}),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ObservationInboxError("stored observation failed schema validation") from exc


class SQLiteObservationInbox:
    """Durable, non-destructive queue keyed by connector and observation identity."""

    def __init__(
        self,
        db_path: str | Path | None = None,
        *,
        busy_timeout_ms: int = _BUSY_TIMEOUT_MS,
        max_pending_global: int | None = None,
        max_pending_per_connector: int | None = None,
    ) -> None:
        if isinstance(busy_timeout_ms, bool) or not isinstance(busy_timeout_ms, int) or not 1 <= busy_timeout_ms <= 30_000:
            raise ValueError("busy_timeout_ms must be an integer between 1 and 30000")
        self._busy_timeout_ms = busy_timeout_ms
        self.max_pending_global = _validate_capacity_limit(max_pending_global, "max_pending_global")
        self.max_pending_per_connector = _validate_capacity_limit(
            max_pending_per_connector, "max_pending_per_connector"
        )
        configured = os.getenv("IA_LAB_OBSERVATION_INBOX_DB", "").strip()
        root = Path(__file__).resolve().parents[1]
        path = Path(db_path).expanduser() if db_path is not None else (
            Path(configured).expanduser() if configured else root / "data" / "observation_inbox.sqlite3"
        )
        self.db_path = path.resolve()
        memory = Path(os.getenv("IA_LAB_MEMORY_DB", str(root / "data" / "project_memory.sqlite3"))).expanduser().resolve()
        outbox = Path(os.getenv("IA_LAB_OUTBOX_DB", str(root / "data" / "local_event_outbox.sqlite3"))).expanduser().resolve()
        if self.db_path in {memory, outbox}:
            raise ValueError("observation inbox database must be separate from Memory and Event Outbox")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @classmethod
    def from_environment(cls) -> "SQLiteObservationInbox":
        """Build the Inbox from validated IA-LAB environment configuration.

        Empty or unset limits preserve the unlimited default. Invalid values
        fail closed during application startup rather than silently disabling
        an operator-specified limit.
        """
        def optional_positive_int(name: str) -> int | None:
            raw = os.getenv(name)
            if raw is None or not raw.strip():
                return None
            try:
                value = int(raw.strip(), 10)
            except ValueError as exc:
                raise ValueError(f"{name} must be a positive integer") from exc
            if value < 1:
                raise ValueError(f"{name} must be a positive integer")
            return value

        raw_timeout = os.getenv("IA_LAB_OBSERVATION_INBOX_BUSY_TIMEOUT_MS", "")
        if raw_timeout.strip():
            try:
                busy_timeout_ms = int(raw_timeout.strip(), 10)
            except ValueError as exc:
                raise ValueError(
                    "IA_LAB_OBSERVATION_INBOX_BUSY_TIMEOUT_MS must be an integer"
                ) from exc
        else:
            busy_timeout_ms = _BUSY_TIMEOUT_MS

        return cls(
            busy_timeout_ms=busy_timeout_ms,
            max_pending_global=optional_positive_int(
                "IA_LAB_OBSERVATION_INBOX_MAX_PENDING_GLOBAL"
            ),
            max_pending_per_connector=optional_positive_int(
                "IA_LAB_OBSERVATION_INBOX_MAX_PENDING_PER_CONNECTOR"
            ),
        )

    @property
    def busy_timeout_ms(self) -> int:
        return self._busy_timeout_ms

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(
            str(self.db_path), timeout=self._busy_timeout_ms / 1000.0, isolation_level=None,
        )
        db.row_factory = sqlite3.Row
        db.execute(f"PRAGMA busy_timeout = {self._busy_timeout_ms}")
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def _initialize(self) -> None:
        with closing(self._connect()) as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.execute("""
                CREATE TABLE IF NOT EXISTS observation_inbox (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    connector_id TEXT NOT NULL,
                    observation_id TEXT NOT NULL,
                    observation_json TEXT NOT NULL,
                    canonical_sha256 TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('pending','acknowledged')),
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    acknowledged_at TEXT,
                    UNIQUE(connector_id, observation_id)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_observation_inbox_pending
                ON observation_inbox(connector_id, status, id)
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS observation_inbox_conflicts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    connector_id TEXT NOT NULL,
                    observation_id TEXT NOT NULL,
                    existing_sha256 TEXT NOT NULL,
                    attempted_sha256 TEXT NOT NULL,
                    detected_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                )
            """)

    @staticmethod
    def _validate_limit(limit: int) -> None:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_BATCH_SIZE:
            raise ValueError(f"limit must be between 1 and {MAX_BATCH_SIZE}")

    def put(self, *, connector_id: str, observation: AgentObservation) -> ObservationInboxReceipt:
        _validate_text(connector_id, "connector_id")
        if not isinstance(observation, AgentObservation):
            raise TypeError("observation must be an AgentObservation")
        # Enforce the smaller evidence budget on the evidence payload first.
        safe_data = sanitize_evidence(
            dict(observation.data),
            evidence_status=observation.evidence_status,
            max_bytes=MAX_EVIDENCE_BYTES,
        )
        record = observation.to_dict()
        record["data"] = safe_data.data
        # Raw metadata is also untrusted: evidence_ref, file_path, source and
        # nested identity/session fields may contain credentials or sensitive paths.
        # Sanitize the complete record before it crosses the durable boundary.
        safe_record = sanitize_evidence(
            record,
            evidence_status=observation.evidence_status,
            max_bytes=MAX_OBSERVATION_BYTES,
        )
        canonical = _canonical(safe_record.data)
        if len(canonical.encode("utf-8")) > MAX_OBSERVATION_BYTES:
            raise ValueError(f"observation exceeds {MAX_OBSERVATION_BYTES} bytes")
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        with closing(self._connect()) as db:
            try:
                db.execute("BEGIN IMMEDIATE")
                existing = db.execute(
                    "SELECT canonical_sha256 FROM observation_inbox WHERE connector_id=? AND observation_id=?",
                    (connector_id, observation.observation_id),
                ).fetchone()
                if existing:
                    if existing["canonical_sha256"] == digest:
                        db.commit()
                        return ObservationInboxReceipt(connector_id, observation.observation_id, "duplicate", digest)
                    db.execute("""
                        INSERT INTO observation_inbox_conflicts
                        (connector_id, observation_id, existing_sha256, attempted_sha256)
                        VALUES (?, ?, ?, ?)
                    """, (connector_id, observation.observation_id, existing["canonical_sha256"], digest))
                    db.commit()
                    return ObservationInboxReceipt(connector_id, observation.observation_id, "conflict", digest)
                if self.max_pending_global is not None:
                    global_pending = int(db.execute(
                        "SELECT COUNT(*) FROM observation_inbox WHERE status='pending'"
                    ).fetchone()[0])
                    if global_pending >= self.max_pending_global:
                        raise InboxCapacityExceeded(
                            scope="global", limit=self.max_pending_global, pending=global_pending
                        )
                if self.max_pending_per_connector is not None:
                    connector_pending = int(db.execute(
                        "SELECT COUNT(*) FROM observation_inbox "
                        "WHERE connector_id=? AND status='pending'",
                        (connector_id,),
                    ).fetchone()[0])
                    if connector_pending >= self.max_pending_per_connector:
                        raise InboxCapacityExceeded(
                            scope=connector_id,
                            limit=self.max_pending_per_connector,
                            pending=connector_pending,
                        )
                db.execute("""
                    INSERT INTO observation_inbox
                    (connector_id, observation_id, observation_json, canonical_sha256, status)
                    VALUES (?, ?, ?, ?, 'pending')
                """, (connector_id, observation.observation_id, canonical, digest))
                db.commit()
                return ObservationInboxReceipt(connector_id, observation.observation_id, "accepted", digest)
            except Exception:
                if db.in_transaction:
                    db.rollback()
                raise

    def collect_pending(self, *, connector_id: str, limit: int = 100) -> tuple[AgentObservation, ...]:
        _validate_text(connector_id, "connector_id")
        self._validate_limit(limit)
        with closing(self._connect()) as db:
            rows = db.execute("""
                SELECT observation_json FROM observation_inbox
                WHERE connector_id=? AND status='pending' ORDER BY id LIMIT ?
            """, (connector_id, limit)).fetchall()
        result = []
        for row in rows:
            try:
                result.append(_observation_from_dict(json.loads(row["observation_json"])))
            except (TypeError, json.JSONDecodeError) as exc:
                raise ObservationInboxError("stored observation JSON is corrupt") from exc
        return tuple(result)

    def acknowledge(self, *, connector_id: str, observation_ids: tuple[str, ...]) -> int:
        _validate_text(connector_id, "connector_id")
        if not isinstance(observation_ids, tuple) or len(observation_ids) > MAX_BATCH_SIZE:
            raise ValueError("observation_ids must be a tuple of at most 1000 identifiers")
        for item in observation_ids:
            _validate_text(item, "observation_id")
        ids = tuple(dict.fromkeys(observation_ids))
        if not ids:
            return 0
        marks = ",".join("?" for _ in ids)
        with closing(self._connect()) as db:
            try:
                db.execute("BEGIN IMMEDIATE")
                changed = db.execute(f"""
                    UPDATE observation_inbox
                    SET status='acknowledged', acknowledged_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                    WHERE connector_id=? AND status='pending' AND observation_id IN ({marks})
                """, (connector_id, *ids)).rowcount
                db.commit()
                return changed
            except Exception:
                if db.in_transaction:
                    db.rollback()
                raise

    def get_stats(self, *, connector_id: str | None = None) -> dict[str, int]:
        if connector_id is not None:
            _validate_text(connector_id, "connector_id")
        with closing(self._connect()) as db:
            if connector_id is None:
                rows = db.execute("SELECT status, COUNT(*) AS n FROM observation_inbox GROUP BY status").fetchall()
                conflicts = db.execute("SELECT COUNT(*) FROM observation_inbox_conflicts").fetchone()[0]
            else:
                rows = db.execute(
                    "SELECT status, COUNT(*) AS n FROM observation_inbox WHERE connector_id=? GROUP BY status",
                    (connector_id,),
                ).fetchall()
                conflicts = db.execute(
                    "SELECT COUNT(*) FROM observation_inbox_conflicts WHERE connector_id=?",
                    (connector_id,),
                ).fetchone()[0]
        stats = {"pending": 0, "acknowledged": 0, "conflict": int(conflicts)}
        for row in rows:
            stats[row["status"]] = int(row["n"])
        return stats


    def check_capacity(
        self,
        *,
        max_pending: int,
        connector_id: str | None = None,
    ) -> dict[str, int | bool | str | None]:
        """Read-only capacity assessment; does not reserve space or reject writes."""
        if isinstance(max_pending, bool) or not isinstance(max_pending, int) or max_pending < 1:
            raise ValueError("max_pending must be a positive integer")
        if connector_id is not None:
            _validate_text(connector_id, "connector_id")
        with closing(self._connect()) as db:
            if connector_id is None:
                pending = int(db.execute(
                    "SELECT COUNT(*) FROM observation_inbox WHERE status='pending'"
                ).fetchone()[0])
                conflicts = int(db.execute(
                    "SELECT COUNT(*) FROM observation_inbox_conflicts"
                ).fetchone()[0])
            else:
                pending = int(db.execute(
                    "SELECT COUNT(*) FROM observation_inbox WHERE connector_id=? AND status='pending'",
                    (connector_id,),
                ).fetchone()[0])
                conflicts = int(db.execute(
                    "SELECT COUNT(*) FROM observation_inbox_conflicts WHERE connector_id=?",
                    (connector_id,),
                ).fetchone()[0])
        remaining = max(0, max_pending - pending)
        return {
            "scope": connector_id,
            "pending": pending,
            "max_pending": max_pending,
            "remaining": remaining,
            "at_capacity": pending >= max_pending,
            "conflicts": conflicts,
        }


    def get_storage_stats(self, *, connector_id: str | None = None) -> dict[str, int]:
        """Return read-only queue and SQLite storage measurements.

        File sizes include the main database and current WAL sidecar separately.
        These are operational observations, not hard storage quotas.
        """
        if connector_id is not None:
            _validate_text(connector_id, "connector_id")
        with closing(self._connect()) as db:
            page_count = int(db.execute("PRAGMA page_count").fetchone()[0])
            page_size = int(db.execute("PRAGMA page_size").fetchone()[0])
            freelist_count = int(db.execute("PRAGMA freelist_count").fetchone()[0])
            if connector_id is None:
                counts = {
                    row["status"]: int(row["n"])
                    for row in db.execute(
                        "SELECT status, COUNT(*) AS n FROM observation_inbox GROUP BY status"
                    ).fetchall()
                }
                conflicts = int(db.execute(
                    "SELECT COUNT(*) FROM observation_inbox_conflicts"
                ).fetchone()[0])
            else:
                counts = {
                    row["status"]: int(row["n"])
                    for row in db.execute(
                        "SELECT status, COUNT(*) AS n FROM observation_inbox "
                        "WHERE connector_id=? GROUP BY status",
                        (connector_id,),
                    ).fetchall()
                }
                conflicts = int(db.execute(
                    "SELECT COUNT(*) FROM observation_inbox_conflicts WHERE connector_id=?",
                    (connector_id,),
                ).fetchone()[0])
        try:
            database_bytes = self.db_path.stat().st_size
        except FileNotFoundError:
            database_bytes = 0
        wal_path = Path(f"{self.db_path}-wal")
        try:
            wal_bytes = wal_path.stat().st_size
        except FileNotFoundError:
            wal_bytes = 0
        return {
            "pending": counts.get("pending", 0),
            "acknowledged": counts.get("acknowledged", 0),
            "conflicts": conflicts,
            "database_bytes": database_bytes,
            "wal_bytes": wal_bytes,
            "page_count": page_count,
            "page_size": page_size,
            "freelist_count": freelist_count,
            "allocated_page_bytes": page_count * page_size,
            "reusable_page_bytes": freelist_count * page_size,
        }


class SQLiteInboxConnector(AgentConnector):
    """Connector facade that durably accepts observations into a SQLite Inbox.

    Producers call ingest() with an already-constructed observation. The
    lifecycle reads pending observations from the Inbox and acknowledges them
    only after the normalized event is durably queued in the Event Outbox.
    This class does not discover agents or capture external activity.
    """

    def __init__(
        self,
        *,
        connector_id: str,
        display_name: str,
        inbox: SQLiteObservationInbox,
        capabilities=None,
    ) -> None:
        self.connector_id = _validate_text(connector_id, "connector_id")
        self.display_name = _validate_text(display_name, "display_name")
        if not isinstance(inbox, SQLiteObservationInbox):
            raise TypeError("inbox must be a SQLiteObservationInbox")
        self._inbox = inbox
        self.capabilities = capabilities or ConnectorCapabilities()
        if not isinstance(self.capabilities, ConnectorCapabilities):
            raise TypeError("capabilities must be ConnectorCapabilities")

    def health(self) -> bool:
        try:
            self._inbox.get_stats(connector_id=self.connector_id)
            return True
        except Exception:
            return False

    def ingest(self, observation: AgentObservation) -> ObservationInboxReceipt:
        """Return only after the observation has been durably committed."""
        return self._inbox.put(
            connector_id=self.connector_id,
            observation=observation,
        )

    def collect(self):
        """Compatibility read; non-destructive by design."""
        return self.collect_pending()

    def collect_pending(self, limit: int = 100) -> tuple[AgentObservation, ...]:
        return self._inbox.collect_pending(
            connector_id=self.connector_id,
            limit=limit,
        )

    def acknowledge(self, observation_ids) -> int:
        return self._inbox.acknowledge(
            connector_id=self.connector_id,
            observation_ids=tuple(observation_ids),
        )
