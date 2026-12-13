import json
import sqlite3

import pytest

from app.project_director_memory import (
    ProjectMemoryReadError,
    ProjectMemoryReader,
)


def make_db(path):
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE project_items (
            item_id TEXT PRIMARY KEY, module_id TEXT NOT NULL,
            section_id TEXT NOT NULL, task TEXT NOT NULL,
            status TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '',
            next_action TEXT NOT NULL DEFAULT '', evidence_json TEXT NOT NULL DEFAULT '[]',
            decision TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL,
            objective TEXT NOT NULL DEFAULT '', work_description TEXT NOT NULL DEFAULT '',
            expected_outcome TEXT NOT NULL DEFAULT '',
            acceptance_criteria_json TEXT NOT NULL DEFAULT '[]',
            maturity TEXT NOT NULL DEFAULT 'initial',
            owner_type TEXT NOT NULL DEFAULT 'unassigned',
            owner_id TEXT NOT NULL DEFAULT '', priority INTEGER NOT NULL DEFAULT 3,
            planned_start TEXT NOT NULL DEFAULT '', planned_finish TEXT NOT NULL DEFAULT '',
            duration_days INTEGER, actual_start TEXT NOT NULL DEFAULT '',
            actual_finish TEXT NOT NULL DEFAULT '',
            dependencies_json TEXT NOT NULL DEFAULT '[]',
            milestone INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE project_activity_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT,
            event_type TEXT NOT NULL, source TEXT NOT NULL,
            summary TEXT NOT NULL, work_item_id TEXT,
            actor_type TEXT NOT NULL, actor_id TEXT, created_at TEXT NOT NULL
        );
    """)
    db.execute(
        """INSERT INTO project_items
        (item_id,module_id,section_id,task,status,updated_at,objective,
         dependencies_json,acceptance_criteria_json)
        VALUES (?,?,?,?,?,?,?,?,?)""",
        ("gpu-runtime/gpu-monitor/0", "gpu-runtime", "gpu-monitor",
         "GPU identity", "planned", "2026-12-13T00:00:00Z",
         "Identify each GPU by UUID", "[]", json.dumps(["UUID recorded"])),
    )
    db.execute(
        """INSERT INTO project_items
        (item_id,module_id,section_id,task,status,updated_at,dependencies_json)
        VALUES (?,?,?,?,?,?,?)""",
        ("gpu-runtime/gpu-monitor/1", "gpu-runtime", "gpu-monitor",
         "VRAM telemetry", "planned", "2026-12-13T00:00:00Z",
         json.dumps(["gpu-runtime/gpu-monitor/0"])),
    )
    db.execute(
        """INSERT INTO project_activity_events
        (event_id,event_type,source,summary,work_item_id,actor_type,actor_id,created_at)
        VALUES (?,?,?,?,?,?,?,?)""",
        ("evt-1", "task_observed", "test", "UUID probe completed",
         "gpu-runtime/gpu-monitor/0", "human", "operator", "2026-12-13T00:01:00Z"),
    )
    db.commit()
    db.close()


def contract():
    return {
        "task_id": "PD-TASK-1",
        "objective": "Implement VRAM telemetry",
        "scope": ["gpu-runtime/gpu-monitor/1"],
        "constraints": ["Read-only source access"],
        "dependencies": ["gpu-runtime/gpu-monitor/1"],
        "acceptance_criteria": ["UUIDs remain separate"],
        "evidence_required": ["pytest output"],
        "assigned_agent_id": "backend-agent",
        "assigned_resource_id": "gpu-rtx-3060",
        "lease_id": "lease-1",
        "phase": "implementation",
        "role": "backend_developer",
    }


def test_reader_builds_context_from_existing_memory(tmp_path):
    path = tmp_path / "memory.sqlite3"
    make_db(path)
    result = ProjectMemoryReader(path).assemble(contract=contract())

    ids = [item["item_id"] for item in result["packet"]["wbs_context"]]
    assert ids == ["gpu-runtime/gpu-monitor/0", "gpu-runtime/gpu-monitor/1"]
    assert result["packet"]["recent_activity"][0]["event_id"] == "evt-1"
    assert result["source_manifest"]["access_mode"] == "read_only"
    assert result["source_manifest"]["verified_evidence_loaded"] == 0


def test_reader_is_read_only(tmp_path):
    path = tmp_path / "memory.sqlite3"
    make_db(path)
    before = path.read_bytes()
    ProjectMemoryReader(path).assemble(contract=contract())
    assert path.read_bytes() == before


def test_missing_database_fails_closed(tmp_path):
    with pytest.raises(ProjectMemoryReadError, match="does not exist"):
        ProjectMemoryReader(tmp_path / "missing.sqlite3").assemble(contract=contract())


def test_invalid_stored_json_fails_closed(tmp_path):
    path = tmp_path / "memory.sqlite3"
    make_db(path)
    db = sqlite3.connect(path)
    db.execute(
        "UPDATE project_items SET dependencies_json='not-json' WHERE item_id=?",
        ("gpu-runtime/gpu-monitor/0",),
    )
    db.commit()
    db.close()
    with pytest.raises(ProjectMemoryReadError, match="Invalid JSON"):
        ProjectMemoryReader(path).assemble(contract=contract())


def test_wbs_limit_fails_closed(tmp_path):
    path = tmp_path / "memory.sqlite3"
    make_db(path)
    with pytest.raises(ProjectMemoryReadError, match="configured limit"):
        ProjectMemoryReader(path, max_work_items=1).assemble(contract=contract())
