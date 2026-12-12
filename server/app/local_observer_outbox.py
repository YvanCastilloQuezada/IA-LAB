"""Durable local event outbox for IA-LAB LO-02A.

This module persists validated ActivityEventInput V2 events locally.
It does not publish HTTP requests or write to the central Activity Ledger.
"""
from __future__ import annotations

import hashlib
import math
from contextlib import closing
import json
import os
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any

from .project_memory import (
    ActivityEventInput,
    MAX_ACTIVITY_EVENT_BYTES,
    activity_event_canonical_json,
)


class OutboxError(RuntimeError):
    pass


class SQLiteEventOutbox:
    def __init__(self, db_path: str | Path | None = None) -> None:
        configured = os.getenv("IA_LAB_OUTBOX_DB", "").strip()

        if db_path is not None:
            self.db_path = Path(db_path).expanduser()
        elif configured:
            self.db_path = Path(configured).expanduser()
        else:
            self.db_path = (
                Path(__file__).resolve().parents[1]
                / "data"
                / "local_event_outbox.sqlite3"
            )

        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            str(self.db_path),
            timeout=10.0,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 10000")
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.execute("""
                CREATE TABLE IF NOT EXISTS local_event_outbox (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    producer_id TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    event_id TEXT,
                    event_json TEXT NOT NULL,
                    fingerprint TEXT NOT NULL,
                    status TEXT NOT NULL
                        CHECK(status IN ('pending','delivered','failed','conflict')),
                    attempt_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT
                        (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    updated_at TEXT NOT NULL DEFAULT
                        (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    delivered_at TEXT,
                    ledger_event_id TEXT,
                    last_error TEXT,
                    UNIQUE(producer_id, idempotency_key)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_local_outbox_pending
                ON local_event_outbox(status, id)
            """)

            # LO-02B.1: additive migration; existing LO-02A rows are preserved.
            columns = {
                row["name"]
                for row in db.execute(
                    "PRAGMA table_info(local_event_outbox)"
                ).fetchall()
            }
            if "lease_token" not in columns:
                db.execute(
                    "ALTER TABLE local_event_outbox ADD COLUMN lease_token TEXT"
                )
            if "lease_expires_at" not in columns:
                db.execute(
                    "ALTER TABLE local_event_outbox ADD COLUMN lease_expires_at REAL"
                )
            if "next_attempt_at" not in columns:
                db.execute(
                    "ALTER TABLE local_event_outbox ADD COLUMN next_attempt_at REAL"
                )
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_local_outbox_claimable
                ON local_event_outbox(status, next_attempt_at, lease_expires_at, id)
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS local_event_outbox_recovery_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    outbox_id INTEGER NOT NULL,
                    operator TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    previous_error TEXT,
                    recovered_at TEXT NOT NULL DEFAULT
                        (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    FOREIGN KEY(outbox_id) REFERENCES local_event_outbox(id)
                )
            """)

    @staticmethod
    def _validate_identity(producer_id: str, idempotency_key: str) -> None:
        if (
            not isinstance(producer_id, str)
            or not producer_id
            or producer_id != producer_id.strip()
        ):
            raise ValueError("producer_id must be a non-empty string without outer whitespace")

        if (
            not isinstance(idempotency_key, str)
            or not idempotency_key
            or idempotency_key != idempotency_key.strip()
        ):
            raise ValueError("idempotency_key must be a non-empty string without outer whitespace")

    def enqueue(
        self,
        event: ActivityEventInput | dict[str, Any],
        *,
        producer_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        validated = (
            event
            if isinstance(event, ActivityEventInput)
            else ActivityEventInput.model_validate(event)
        )

        resolved_producer = (
            producer_id if producer_id is not None else validated.producer_id
        )
        resolved_key = (
            idempotency_key if idempotency_key is not None
            else validated.idempotency_key
        )

        self._validate_identity(resolved_producer or "", resolved_key or "")

        if validated.schema_version != 2:
            raise ValueError("Outbox accepts only ActivityEventInput schema V2")

        if validated.producer_id != resolved_producer:
            raise ValueError("producer_id does not match event identity")
        if validated.idempotency_key != resolved_key:
            raise ValueError("idempotency_key does not match event identity")

        canonical = activity_event_canonical_json(validated)
        encoded = canonical.encode("utf-8")

        if len(encoded) > MAX_ACTIVITY_EVENT_BYTES:
            raise ValueError("event exceeds MAX_ACTIVITY_EVENT_BYTES")

        fingerprint = hashlib.sha256(encoded).hexdigest()

        # LO-01 V2 no define event_id: debe permanecer None.
        # El puente LO-03 conserva su identidad original en el payload.
        payload = validated.payload or {}
        candidate_event_id = (
            payload.get("lo03_event_id")
            if isinstance(payload, dict)
            else None
        )
        event_id = (
            candidate_event_id
            if isinstance(candidate_event_id, str)
            and candidate_event_id.strip()
            else None
        )

        connection = self._connect()

        try:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                """
                SELECT id, fingerprint, status, event_id
                FROM local_event_outbox
                WHERE producer_id = ? AND idempotency_key = ?
                """,
                (resolved_producer, resolved_key),
            ).fetchone()

            if existing:
                if existing["fingerprint"] != fingerprint:
                    # Integrity conflict: never mutate the original event.
                    connection.commit()
                    return {
                        "status": "conflict",
                        "duplicate": False,
                        "event_id": existing["event_id"],
                        "outbox_id": existing["id"],
                        "detail": "Idempotency identity reused with different content",
                    }

                connection.commit()
                return {
                    "status": "duplicate",
                    "duplicate": True,
                    "event_id": existing["event_id"],
                    "outbox_id": existing["id"],
                }

            cursor = connection.execute(
                """
                INSERT INTO local_event_outbox (
                    producer_id, idempotency_key, event_id,
                    event_json, fingerprint, status
                )
                VALUES (?, ?, ?, ?, ?, 'pending')
                """,
                (
                    resolved_producer,
                    resolved_key,
                    event_id,
                    canonical,
                    fingerprint,
                ),
            )
            outbox_id = cursor.lastrowid
            connection.commit()

            return {
                "status": "queued",
                "duplicate": False,
                "event_id": event_id,
                "outbox_id": outbox_id,
            }
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def list_pending(self, limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1 or limit > 10000:
            raise ValueError("limit must be between 1 and 10000")

        with closing(self._connect()) as db:
            rows = db.execute(
                """
                SELECT *
                FROM local_event_outbox
                WHERE status = 'pending'
                ORDER BY id
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

        result = []
        for row in rows:
            item = dict(row)
            item["event"] = json.loads(item.pop("event_json"))
            result.append(item)
        return result

    def claim_pending(
        self,
        limit: int = 25,
        *,
        lease_seconds: int = 30,
    ) -> list[dict[str, Any]]:
        """Atomically claim pending events using per-row fencing tokens."""
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int) or not 1 <= lease_seconds <= 3600:
            raise ValueError("lease_seconds must be between 1 and 3600")

        now = time.time()
        expires = now + lease_seconds
        connection = self._connect()

        try:
            connection.execute("BEGIN IMMEDIATE")
            rows = connection.execute(
                """
                SELECT id
                FROM local_event_outbox
                WHERE status = 'pending'
                  AND (next_attempt_at IS NULL OR next_attempt_at <= ?)
                  AND (lease_token IS NULL OR lease_expires_at IS NULL
                       OR lease_expires_at <= ?)
                ORDER BY id
                LIMIT ?
                """,
                (now, now, limit),
            ).fetchall()

            claimed = []
            for row in rows:
                token = uuid.uuid4().hex
                cursor = connection.execute(
                    """
                    UPDATE local_event_outbox
                    SET lease_token = ?,
                        lease_expires_at = ?,
                        updated_at = strftime('%Y-%m-%dT%H:%M:%fZ','now')
                    WHERE id = ?
                      AND status = 'pending'
                      AND (lease_token IS NULL OR lease_expires_at IS NULL
                           OR lease_expires_at <= ?)
                    """,
                    (token, expires, row["id"], now),
                )
                if cursor.rowcount != 1:
                    continue

                item = connection.execute(
                    "SELECT * FROM local_event_outbox WHERE id = ?",
                    (row["id"],),
                ).fetchone()
                if item is not None:
                    record = dict(item)
                    record["event"] = json.loads(record.pop("event_json"))
                    claimed.append(record)

            connection.commit()
            return claimed
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def renew_lease(
        self,
        producer_id: str,
        idempotency_key: str,
        lease_token: str,
        *,
        lease_seconds: int,
    ) -> bool:
        """Extend an active lease without allowing expired-token resurrection."""
        self._validate_identity(producer_id, idempotency_key)

        if not isinstance(lease_token, str) or not lease_token.strip():
            raise ValueError("lease_token must be a non-empty string")
        if (
            isinstance(lease_seconds, bool)
            or not isinstance(lease_seconds, int)
            or not 1 <= lease_seconds <= 3600
        ):
            raise ValueError("lease_seconds must be between 1 and 3600")

        now = time.time()
        expires = now + lease_seconds

        with closing(self._connect()) as db:
            cursor = db.execute(
                """
                UPDATE local_event_outbox
                SET lease_expires_at = ?,
                    updated_at = strftime('%Y-%m-%dT%H:%M:%fZ','now')
                WHERE producer_id = ?
                  AND idempotency_key = ?
                  AND status = 'pending'
                  AND lease_token = ?
                  AND lease_expires_at > ?
                """,
                (
                    expires,
                    producer_id,
                    idempotency_key,
                    lease_token,
                    now,
                ),
            )
            return cursor.rowcount == 1

    def mark_delivered(
        self,
        producer_id: str,
        idempotency_key: str,
        ledger_event_id: str,
        *,
        lease_token: str | None = None,
    ) -> bool:
        self._validate_identity(producer_id, idempotency_key)
        if (
            not isinstance(ledger_event_id, str)
            or not ledger_event_id
            or ledger_event_id != ledger_event_id.strip()
        ):
            raise ValueError(
                "ledger_event_id must be a non-empty string without outer whitespace"
            )

        now = time.time()
        if lease_token is None:
            lease_clause = "lease_token IS NULL"
            params = (ledger_event_id, producer_id, idempotency_key)
        else:
            if not isinstance(lease_token, str) or not lease_token.strip():
                raise ValueError("lease_token must be a non-empty string")
            lease_clause = "lease_token = ? AND lease_expires_at > ?"
            params = (
                ledger_event_id, producer_id, idempotency_key,
                lease_token, now,
            )

        with closing(self._connect()) as db:
            cursor = db.execute(
                f"""
                UPDATE local_event_outbox
                SET status = 'delivered',
                    ledger_event_id = ?,
                    delivered_at = strftime('%Y-%m-%dT%H:%M:%fZ','now'),
                    updated_at = strftime('%Y-%m-%dT%H:%M:%fZ','now'),
                    last_error = NULL,
                    lease_token = NULL,
                    lease_expires_at = NULL
                WHERE producer_id = ?
                  AND idempotency_key = ?
                  AND status = 'pending'
                  AND {lease_clause}
                """,
                params,
            )
            return cursor.rowcount == 1

    def mark_failed(
        self,
        producer_id: str,
        idempotency_key: str,
        error: str,
        *,
        retryable: bool,
        lease_token: str | None = None,
        retry_after_seconds: float = 0,
    ) -> bool:
        self._validate_identity(producer_id, idempotency_key)
        if (
            not isinstance(retry_after_seconds, (int, float))
            or isinstance(retry_after_seconds, bool)
            or not math.isfinite(retry_after_seconds)
            or retry_after_seconds < 0
        ):
            raise ValueError("retry_after_seconds must be non-negative")

        status = "pending" if retryable else "failed"
        now = time.time()
        next_attempt = now + retry_after_seconds if retryable else None
        if next_attempt is not None and not math.isfinite(next_attempt):
            raise ValueError("next_attempt_at must be finite")

        if lease_token is None:
            lease_clause = "lease_token IS NULL"
            params = (
                status, str(error)[:2000], next_attempt,
                producer_id, idempotency_key,
            )
        else:
            if not isinstance(lease_token, str) or not lease_token.strip():
                raise ValueError("lease_token must be a non-empty string")
            lease_clause = "lease_token = ? AND lease_expires_at > ?"
            params = (
                status, str(error)[:2000], next_attempt,
                producer_id, idempotency_key, lease_token, now,
            )

        with closing(self._connect()) as db:
            cursor = db.execute(
                f"""
                UPDATE local_event_outbox
                SET status = ?,
                    attempt_count = attempt_count + 1,
                    last_error = ?,
                    next_attempt_at = ?,
                    lease_token = NULL,
                    lease_expires_at = NULL,
                    updated_at = strftime('%Y-%m-%dT%H:%M:%fZ','now')
                WHERE producer_id = ?
                  AND idempotency_key = ?
                  AND status = 'pending'
                  AND {lease_clause}
                """,
                params,
            )
            return cursor.rowcount == 1

    def mark_conflict(
        self,
        producer_id: str,
        idempotency_key: str,
        error: str,
        *,
        lease_token: str,
    ) -> bool:
        self._validate_identity(producer_id, idempotency_key)
        if not isinstance(lease_token, str) or not lease_token.strip():
            raise ValueError("lease_token must be a non-empty string")

        now = time.time()
        with closing(self._connect()) as db:
            cursor = db.execute(
                """
                UPDATE local_event_outbox
                SET status = 'conflict',
                    attempt_count = attempt_count + 1,
                    last_error = ?,
                    lease_token = NULL,
                    lease_expires_at = NULL,
                    updated_at = strftime('%Y-%m-%dT%H:%M:%fZ','now')
                WHERE producer_id = ?
                  AND idempotency_key = ?
                  AND status = 'pending'
                  AND lease_token = ?
                  AND lease_expires_at > ?
                """,
                (
                    str(error)[:2000], producer_id, idempotency_key,
                    lease_token, now,
                ),
            )
            return cursor.rowcount == 1

    def recover_failed(
        self,
        outbox_id: int,
        *,
        operator: str,
        reason: str,
    ) -> bool:
        """Explicitly requeue one permanently failed event with an audit record.

        Event identity and payload are never changed. Delivered, conflicted,
        leased, or already-recovered rows cannot be reactivated.
        """
        if isinstance(outbox_id, bool) or not isinstance(outbox_id, int) or outbox_id < 1:
            raise ValueError("outbox_id must be a positive integer")
        if not isinstance(operator, str) or not operator.strip() or operator != operator.strip():
            raise ValueError("operator must be a non-empty string without outer whitespace")
        if len(operator) > 128:
            raise ValueError("operator must not exceed 128 characters")
        if not isinstance(reason, str) or not reason.strip() or reason != reason.strip():
            raise ValueError("reason must be a non-empty string without outer whitespace")
        if len(reason) > 1000:
            raise ValueError("reason must not exceed 1000 characters")

        with closing(self._connect()) as db:
            try:
                db.execute("BEGIN IMMEDIATE")
                row = db.execute(
                    """
                    SELECT status, last_error, ledger_event_id, lease_token
                    FROM local_event_outbox
                    WHERE id = ?
                    """,
                    (outbox_id,),
                ).fetchone()
                if (
                    row is None
                    or row["status"] != "failed"
                    or row["ledger_event_id"] is not None
                    or row["lease_token"] is not None
                ):
                    db.rollback()
                    return False

                cursor = db.execute(
                    """
                    UPDATE local_event_outbox
                    SET status = 'pending',
                        last_error = NULL,
                        next_attempt_at = NULL,
                        lease_token = NULL,
                        lease_expires_at = NULL,
                        updated_at = strftime('%Y-%m-%dT%H:%M:%fZ','now')
                    WHERE id = ?
                      AND status = 'failed'
                      AND ledger_event_id IS NULL
                      AND lease_token IS NULL
                    """,
                    (outbox_id,),
                )
                if cursor.rowcount != 1:
                    db.rollback()
                    return False

                db.execute(
                    """
                    INSERT INTO local_event_outbox_recovery_audit (
                        outbox_id, operator, reason, previous_error
                    ) VALUES (?, ?, ?, ?)
                    """,
                    (outbox_id, operator, reason, row["last_error"]),
                )
                db.commit()
                return True
            except Exception:
                db.rollback()
                raise

    def get_stats(self) -> dict[str, int]:
        with closing(self._connect()) as db:
            rows = db.execute(
                """
                SELECT status, COUNT(*) AS total
                FROM local_event_outbox
                GROUP BY status
                """
            ).fetchall()

        stats = {
            "pending": 0,
            "delivered": 0,
            "failed": 0,
            "conflict": 0,
            "total": 0,
        }
        for row in rows:
            stats[row["status"]] = row["total"]
            stats["total"] += row["total"]
        return stats
