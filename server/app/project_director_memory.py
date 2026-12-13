"""Read-only adapter from IA-LAB Project Memory SQLite to Project Director context.

This adapter never creates, migrates, or writes the project-memory database.
Only WBS records and activity metadata are currently authoritative inputs.
The current Project Memory schema has no independently verified evidence ledger;
therefore this adapter deliberately supplies no evidence or inferred decisions.
"""
from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import quote

from .project_director_context import assemble_task_context


DEFAULT_EVENT_SCAN_LIMIT = 200


class ProjectMemoryReadError(RuntimeError):
    """Raised when the existing Project Memory store cannot be read safely."""


def project_memory_path() -> Path:
    configured = os.getenv("IA_LAB_MEMORY_DB")
    if configured:
        return Path(configured).expanduser()
    return Path(__file__).resolve().parents[1] / "data" / "project_memory.sqlite3"


class ProjectMemoryReader:
    """Read-only, bounded reader for the existing IA-LAB project-memory database."""

    def __init__(
        self,
        path: str | Path | None = None,
        *,
        max_work_items: int = 5000,
        event_scan_limit: int = DEFAULT_EVENT_SCAN_LIMIT,
    ) -> None:
        self.path = Path(path).expanduser() if path is not None else project_memory_path()
        if not 1 <= max_work_items <= 50000:
            raise ValueError("max_work_items must be between 1 and 50000")
        if not 1 <= event_scan_limit <= 5000:
            raise ValueError("event_scan_limit must be between 1 and 5000")
        self.max_work_items = max_work_items
        self.event_scan_limit = event_scan_limit

    def _connect_readonly(self) -> sqlite3.Connection:
        if not self.path.is_file():
            raise ProjectMemoryReadError(f"Project Memory database does not exist: {self.path}")
        uri = f"file:{quote(self.path.resolve().as_posix(), safe='/')}?mode=ro"
        try:
            db = sqlite3.connect(uri, uri=True, timeout=5.0)
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA busy_timeout=5000")
            return db
        except sqlite3.Error as exc:
            raise ProjectMemoryReadError("Unable to open Project Memory in read-only mode") from exc

    @staticmethod
    def _tables(db: sqlite3.Connection) -> set[str]:
        return {
            row["name"] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }

    @staticmethod
    def _decode_json(value: Any, *, field: str, fallback: Any) -> Any:
        if value in (None, ""):
            return fallback
        try:
            return json.loads(value)
        except (TypeError, json.JSONDecodeError) as exc:
            raise ProjectMemoryReadError(
                f"Invalid JSON stored in Project Memory field: {field}"
            ) from exc

    @classmethod
    def _work_item(cls, row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["evidence"] = cls._decode_json(
            item.pop("evidence_json", "[]"), field="project_items.evidence_json", fallback=[]
        )
        item["acceptance_criteria"] = cls._decode_json(
            item.pop("acceptance_criteria_json", "[]"),
            field="project_items.acceptance_criteria_json", fallback=[]
        )
        item["dependencies"] = cls._decode_json(
            item.pop("dependencies_json", "[]"),
            field="project_items.dependencies_json", fallback=[]
        )
        item["milestone"] = bool(item.get("milestone", 0))
        return item

    def _load_work_items(self, db: sqlite3.Connection) -> list[dict[str, Any]]:
        rows = db.execute(
            "SELECT * FROM project_items ORDER BY item_id LIMIT ?",
            (self.max_work_items + 1,),
        ).fetchall()
        if len(rows) > self.max_work_items:
            raise ProjectMemoryReadError(
                f"Project Memory contains more than the configured limit of {self.max_work_items} WBS items"
            )
        return [self._work_item(row) for row in rows]

    def _load_activity(
        self,
        db: sqlite3.Connection,
        item_ids: list[str],
    ) -> tuple[list[dict[str, Any]], bool]:
        if not item_ids:
            return [], False
        placeholders = ",".join("?" for _ in item_ids)
        rows = db.execute(
            f"""SELECT id,event_id,event_type,source,summary,work_item_id,
                       actor_type,actor_id,created_at
                FROM project_activity_events
                WHERE work_item_id IN ({placeholders})
                ORDER BY id DESC LIMIT ?""",
            (*item_ids, self.event_scan_limit + 1),
        ).fetchall()
        truncated = len(rows) > self.event_scan_limit
        events = []
        for row in rows[:self.event_scan_limit]:
            events.append({
                "event_id": row["event_id"] or str(row["id"]),
                "event_type": row["event_type"],
                "item_id": row["work_item_id"],
                "summary": row["summary"],
                "actor_type": row["actor_type"],
                "actor_id": row["actor_id"],
                "created_at": row["created_at"],
            })
        return events, truncated

    def assemble(
        self,
        *,
        contract: Any,
        project: dict[str, Any] | None = None,
        max_chars: int = 48_000,
        max_wbs_items: int = 40,
        max_events: int = 20,
    ) -> dict[str, Any]:
        """Load authoritative WBS/activity records and assemble a deterministic packet."""
        if not 1 <= max_wbs_items <= 900:
            raise ValueError("max_wbs_items must be between 1 and 900")
        if max_events < 0:
            raise ValueError("max_events cannot be negative")
        db = self._connect_readonly()
        try:
            tables = self._tables(db)
            required = {"project_items", "project_activity_events"}
            missing = sorted(required - tables)
            if missing:
                raise ProjectMemoryReadError(
                    "Project Memory schema is incomplete; missing tables: " + ", ".join(missing)
                )

            work_items = self._load_work_items(db)
            # First pass determines the dependency closure without injecting unrelated activity.
            preliminary = assemble_task_context(
                contract=contract,
                project=project,
                work_items=work_items,
                max_chars=max(250_000, max_chars),
                max_wbs_items=max_wbs_items,
                max_decisions=0,
                max_evidence=0,
                max_events=0,
            )
            linked_ids = [
                str(item["item_id"])
                for item in preliminary["packet"]["wbs_context"]
                if item.get("item_id")
            ]
            activity, activity_truncated = self._load_activity(db, linked_ids)
            assembled = assemble_task_context(
                contract=contract,
                project=project,
                work_items=work_items,
                recent_events=activity,
                max_chars=max_chars,
                max_wbs_items=max_wbs_items,
                max_decisions=0,
                max_evidence=0,
                max_events=max_events,
            )
            assembled["source_manifest"] = {
                "source": "ia_lab_project_memory_sqlite",
                "database_path": str(self.path),
                "access_mode": "read_only",
                "wbs_item_count": len(work_items),
                "activity_records_loaded": len(activity),
                "activity_scan_truncated": activity_truncated,
                "decisions_loaded": 0,
                "verified_evidence_loaded": 0,
                "limitations": [
                    "Current Project Memory schema has no independent verified-evidence ledger.",
                    "WBS decision text is not promoted to an approved decision record.",
                ],
            }
            return assembled
        except sqlite3.Error as exc:
            raise ProjectMemoryReadError("Project Memory read failed") from exc
        finally:
            db.close()
