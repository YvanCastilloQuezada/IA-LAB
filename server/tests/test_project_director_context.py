from __future__ import annotations

import json

import pytest

from app.project_director_context import (
    ContextAssemblyError,
    assemble_task_context,
)


def contract():
    return {
        "task_id": "TASK-10",
        "contract_version": 1,
        "role": "backend_developer",
        "phase": "implementation",
        "objective": "Implement the observation endpoint",
        "scope": ["server/app/observations.py", "WBS-2"],
        "constraints": ["Do not modify control plane"],
        "dependencies": ["WBS-1"],
        "acceptance_criteria": ["API tests pass"],
        "evidence_required": ["pytest report", "commit hash"],
        "assigned_agent_id": "agent-backend",
        "assigned_resource_id": "gpu-rtx-3060",
        "context_tokens": 8192,
        "lease_id": "LEASE-10",
    }


def test_context_contains_contract_wbs_and_only_verified_independent_evidence():
    result = assemble_task_context(
        contract=contract(),
        project={"project_id": "P1", "name": "IA-LAB", "private_token": "do-not-leak"},
        work_items=[
            {"item_id": "WBS-1", "task": "Define API contract", "status": "accepted", "dependencies": []},
            {"item_id": "WBS-2", "task": "Implement API", "status": "in_progress", "dependencies": ["WBS-1"]},
        ],
        evidence=[
            {"evidence_id": "E1", "task_id": "TASK-10", "status": "verified",
             "verifier_id": "qa-1", "sha256": "abc", "payload": "large secret payload"},
            {"evidence_id": "E2", "task_id": "TASK-10", "status": "submitted",
             "verifier_id": "qa-1", "sha256": "not-verified"},
            {"evidence_id": "E3", "task_id": "TASK-10", "status": "verified",
             "verifier_id": "agent-backend", "sha256": "self-verified"},
        ],
    )

    packet = result["packet"]
    assert packet["task_contract"]["task_id"] == "TASK-10"
    assert [item["item_id"] for item in packet["wbs_context"]] == ["WBS-1", "WBS-2"]
    assert [item["evidence_id"] for item in packet["verified_evidence"]] == ["E1"]
    assert "do-not-leak" not in result["serialized"]
    assert "large secret payload" not in result["serialized"]
    assert "private_token" not in result["serialized"]


def test_context_is_deterministic_and_hashes_exact_serialization():
    args = {"contract": contract(), "work_items": [
        {"item_id": "WBS-1", "task": "Prerequisite", "dependencies": []},
    ]}
    first = assemble_task_context(**args)
    second = assemble_task_context(**args)
    assert first["serialized"] == second["serialized"]
    assert first["sha256"] == second["sha256"]


def test_missing_contract_fields_fail_closed():
    invalid = contract()
    invalid["lease_id"] = ""
    with pytest.raises(ContextAssemblyError, match="lease_id"):
        assemble_task_context(contract=invalid)


def test_duplicate_wbs_ids_are_rejected():
    with pytest.raises(ContextAssemblyError, match="duplicate"):
        assemble_task_context(
            contract=contract(),
            work_items=[
                {"item_id": "WBS-1", "task": "A"},
                {"item_id": "WBS-1", "task": "B"},
            ],
        )


def test_unverified_evidence_is_never_included():
    result = assemble_task_context(
        contract=contract(),
        evidence=[{"evidence_id": "E1", "task_id": "TASK-10",
                   "status": "submitted", "verifier_id": "qa-1"}],
    )
    assert result["packet"]["verified_evidence"] == []
    assert result["packet"]["omissions"]["unverified_evidence_included"] is False


def test_context_refuses_to_truncate_mandatory_contract():
    huge = contract()
    huge["objective"] = "x" * 5000
    with pytest.raises(ContextAssemblyError, match="mandatory"):
        assemble_task_context(contract=huge, max_chars=2000)


def test_secret_like_keys_are_redacted_in_relevant_records():
    result = assemble_task_context(
        contract=contract(),
        decisions=[{
            "decision_id": "D1", "task_id": "TASK-10", "status": "approved",
            "title": "API decision", "rationale": "Use API",
            "access_token": "credential-value",
        }],
    )
    assert "credential-value" not in result["serialized"]
    assert "[REDACTED]" in result["serialized"]


def test_dependency_closure_reports_missing_ids():
    result = assemble_task_context(
        contract=contract(),
        work_items=[{"item_id": "WBS-2", "task": "Implement", "dependencies": ["WBS-MISSING"]}],
    )
    assert "WBS-1" in result["packet"]["omissions"]["missing_dependency_ids"]
    assert "WBS-MISSING" in result["packet"]["omissions"]["missing_dependency_ids"]


def test_character_limit_trims_low_priority_sections_first():
    result = assemble_task_context(
        contract=contract(),
        decisions=[{
            "decision_id": f"D{i}", "task_id": "TASK-10", "status": "approved",
            "title": "Decision " + ("x" * 200), "rationale": "r" * 200,
        } for i in range(10)],
        recent_events=[{
            "event_id": f"EV{i}", "task_id": "TASK-10",
            "event_type": "update", "summary": "s" * 200,
        } for i in range(10)],
        max_chars=4000,
    )
    assert result["character_count"] <= 4000
    assert result["packet"]["omissions"].get("recent_activity_trimmed") or result["packet"]["omissions"].get("decisions_trimmed")
    json.loads(result["serialized"])
