"""Transactional persistence and capacity-safe leases for Project Director.

This module is deliberately independent from FastAPI and model runtimes. It
persists issued task contracts and enforces per-resource slot limits in SQLite.
It does not grant operating-system permissions or launch agents.
"""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator

from .project_director_team import RoleLease, ResourceProfile, TaskContract


ACTIVE = "active"
RELEASED = "released"
EXPIRED = "expired"


class SchedulerStoreError(RuntimeError):
    """Raised when a contract or resource lease violates store invariants."""


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _stamp(value: datetime) -> str:
    if value.tzinfo is None:
        raise ValueError("timestamps must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat()


def default_store_path() -> Path:
    configured = os.getenv("IA_LAB_MEMORY_DB")
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parents[1] / "data" / "project_memory.sqlite3"


class ProjectDirectorStore:
    """SQLite-backed contract registry and atomic resource-slot allocator."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path is not None else default_store_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=15.0, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=15000")
        db.execute("PRAGMA foreign_keys=ON")
        return db

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def initialize(self) -> None:
        with self._transaction() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS pd_task_contracts (
                    task_id TEXT PRIMARY KEY,
                    contract_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS pd_resource_leases (
                    lease_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL REFERENCES pd_task_contracts(task_id),
                    resource_id TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('active','released','expired')),
                    issued_at TEXT NOT NULL,
                    heartbeat_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    released_at TEXT
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_pd_leases_capacity
                ON pd_resource_leases(resource_id, status, expires_at)
            """)
            db.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS idx_pd_one_active_lease_per_task
                ON pd_resource_leases(task_id) WHERE status='active'
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS pd_scheduler_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    lease_id TEXT NOT NULL,
                    task_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    event_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)

    @staticmethod
    def _event(
        db: sqlite3.Connection, lease_id: str, task_id: str,
        event_type: str, payload: dict, at: str,
    ) -> None:
        db.execute(
            """INSERT INTO pd_scheduler_events
               (lease_id,task_id,event_type,event_json,created_at)
               VALUES (?,?,?,?,?)""",
            (lease_id, task_id, event_type,
             json.dumps(payload, sort_keys=True, separators=(",", ":")), at),
        )

    def acquire(
        self,
        contract: TaskContract,
        lease: RoleLease,
        resource: ResourceProfile,
        *,
        ttl_seconds: int = 300,
        now: datetime | None = None,
    ) -> dict:
        """Persist a contract and atomically reserve one of its resource's slots."""
        if ttl_seconds < 15 or ttl_seconds > 86400:
            raise SchedulerStoreError("ttl_seconds must be between 15 and 86400")
        if contract.task_id != lease.task_id:
            raise SchedulerStoreError("contract and lease task_id differ")
        if contract.lease_id != lease.lease_id:
            raise SchedulerStoreError("contract and lease lease_id differ")
        if contract.assigned_resource_id != resource.resource_id:
            raise SchedulerStoreError("contract resource does not match resource profile")
        if lease.resource_id != resource.resource_id:
            raise SchedulerStoreError("lease resource does not match resource profile")
        if not resource.available or resource.max_concurrent_slots < 1:
            raise SchedulerStoreError("resource is unavailable or has no capacity")
        current = now or utc_now()
        issued = _stamp(current)
        expiry = _stamp(current + timedelta(seconds=ttl_seconds))
        contract_json = json.dumps(
            contract.__dict__, sort_keys=True, separators=(",", ":"),
            default=lambda value: value.value if hasattr(value, "value") else list(value),
        )

        with self._transaction() as db:
            # Expiry is evaluated inside the same write lock as capacity allocation.
            expired = db.execute(
                """SELECT lease_id,task_id FROM pd_resource_leases
                   WHERE resource_id=? AND status='active' AND expires_at<=?""",
                (resource.resource_id, issued),
            ).fetchall()
            for row in expired:
                db.execute(
                    """UPDATE pd_resource_leases SET status='expired'
                       WHERE lease_id=? AND status='active'""",
                    (row["lease_id"],),
                )
                self._event(db, row["lease_id"], row["task_id"], "lease_expired", {}, issued)

            existing = db.execute(
                "SELECT task_id FROM pd_task_contracts WHERE task_id=?",
                (contract.task_id,),
            ).fetchone()
            if existing:
                raise SchedulerStoreError("task_id already has a persisted contract")

            active = db.execute(
                """SELECT COUNT(*) AS n FROM pd_resource_leases
                   WHERE resource_id=? AND status='active' AND expires_at>?""",
                (resource.resource_id, issued),
            ).fetchone()["n"]
            if active >= resource.max_concurrent_slots:
                raise SchedulerStoreError("resource capacity exhausted")

            db.execute(
                "INSERT INTO pd_task_contracts(task_id,contract_json,created_at) VALUES(?,?,?)",
                (contract.task_id, contract_json, issued),
            )
            db.execute(
                """INSERT INTO pd_resource_leases
                   (lease_id,task_id,resource_id,agent_id,status,issued_at,
                    heartbeat_at,expires_at)
                   VALUES(?,?,?,?,?,?,?,?)""",
                (lease.lease_id, lease.task_id, resource.resource_id,
                 contract.assigned_agent_id, ACTIVE, issued, issued, expiry),
            )
            self._event(db, lease.lease_id, lease.task_id, "lease_acquired",
                        {"resource_id": resource.resource_id, "expires_at": expiry}, issued)

        return {"lease_id": lease.lease_id, "task_id": lease.task_id,
                "resource_id": resource.resource_id, "status": ACTIVE,
                "issued_at": issued, "expires_at": expiry}

    def heartbeat(
        self, lease_id: str, agent_id: str, *, ttl_seconds: int = 300,
        now: datetime | None = None,
    ) -> str:
        if ttl_seconds < 15 or ttl_seconds > 86400:
            raise SchedulerStoreError("ttl_seconds must be between 15 and 86400")
        current = now or utc_now()
        stamp = _stamp(current)
        expiry = _stamp(current + timedelta(seconds=ttl_seconds))
        expired = False
        with self._transaction() as db:
            row = db.execute(
                "SELECT * FROM pd_resource_leases WHERE lease_id=?", (lease_id,)
            ).fetchone()
            if not row:
                raise SchedulerStoreError("lease not found")
            if row["agent_id"] != agent_id:
                raise SchedulerStoreError("lease owner mismatch")
            if row["status"] != ACTIVE:
                raise SchedulerStoreError("lease is not active")
            if row["expires_at"] <= stamp:
                db.execute(
                    "UPDATE pd_resource_leases SET status='expired' WHERE lease_id=?",
                    (lease_id,),
                )
                self._event(db, lease_id, row["task_id"], "lease_expired", {}, stamp)
                expired = True
            else:
                db.execute(
                    """UPDATE pd_resource_leases SET heartbeat_at=?,expires_at=?
                       WHERE lease_id=? AND status='active'""",
                    (stamp, expiry, lease_id),
                )
                self._event(db, lease_id, row["task_id"], "lease_heartbeat",
                            {"expires_at": expiry}, stamp)
        if expired:
            raise SchedulerStoreError("lease is not active")
        return expiry

    def release(
        self, lease_id: str, agent_id: str, *, now: datetime | None = None,
    ) -> None:
        stamp = _stamp(now or utc_now())
        with self._transaction() as db:
            row = db.execute(
                "SELECT * FROM pd_resource_leases WHERE lease_id=?", (lease_id,)
            ).fetchone()
            if not row:
                raise SchedulerStoreError("lease not found")
            if row["agent_id"] != agent_id:
                raise SchedulerStoreError("lease owner mismatch")
            if row["status"] != ACTIVE:
                raise SchedulerStoreError("only an active lease can be released")
            db.execute(
                """UPDATE pd_resource_leases SET status='released',released_at=?
                   WHERE lease_id=? AND status='active'""",
                (stamp, lease_id),
            )
            self._event(db, lease_id, row["task_id"], "lease_released", {}, stamp)

    def get_lease(self, lease_id: str) -> dict | None:
        db = self._connect()
        try:
            row = db.execute(
                "SELECT * FROM pd_resource_leases WHERE lease_id=?", (lease_id,)
            ).fetchone()
            return dict(row) if row else None
        finally:
            db.close()

    def get_contract(self, task_id: str) -> dict | None:
        db = self._connect()
        try:
            row = db.execute(
                "SELECT contract_json FROM pd_task_contracts WHERE task_id=?",
                (task_id,),
            ).fetchone()
            return json.loads(row["contract_json"]) if row else None
        finally:
            db.close()

    def list_events(self, lease_id: str) -> list[dict]:
        db = self._connect()
        try:
            rows = db.execute(
                """SELECT event_type,event_json,created_at FROM pd_scheduler_events
                   WHERE lease_id=? ORDER BY event_id""", (lease_id,)
            ).fetchall()
            return [{"event_type": row["event_type"],
                     "payload": json.loads(row["event_json"]),
                     "created_at": row["created_at"]} for row in rows]
        finally:
            db.close()
