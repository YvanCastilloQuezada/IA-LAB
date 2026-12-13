"""Deterministic, bounded context assembly for Project Director task execution.

Only explicitly supplied project records are considered. This module does not
query an LLM, infer missing facts, or treat unverified evidence as authoritative.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, is_dataclass
from enum import Enum
from typing import Any, Iterable


SECRET_KEY = re.compile(
    r"(?:password|passwd|secret|token|api[_-]?key|private[_-]?key|credential)",
    re.IGNORECASE,
)
MAX_DEFAULT_CHARS = 48_000


class ContextAssemblyError(ValueError):
    """Raised when a context request is invalid or exceeds safe bounds."""


def _plain(value: Any) -> Any:
    if is_dataclass(value):
        return _plain(asdict(value))
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (set, frozenset)):
        return [_plain(item) for item in sorted(value, key=repr)]
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _redact(value: Any) -> Any:
    """Redact secret-like fields recursively; never serialize secret values."""
    if isinstance(value, dict):
        cleaned = {}
        for key, item in value.items():
            if SECRET_KEY.search(str(key)):
                cleaned[str(key)] = "[REDACTED]"
            else:
                cleaned[str(key)] = _redact(item)
        return cleaned
    if isinstance(value, list):
        return [_redact(item) for item in value]
    if isinstance(value, str):
        # Avoid embedding common credential assignment patterns in free text.
        return re.sub(
            r"(?i)\b(password|passwd|secret|api[_-]?key|access[_-]?token)"
            r"(\s*[:=]\s*)[^\s,;]+",
            r"\1\2[REDACTED]", value,
        )
    return value


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _contract_payload(contract: Any) -> dict[str, Any]:
    data = _plain(contract)
    if not isinstance(data, dict):
        raise ContextAssemblyError("task contract must be a mapping or dataclass")
    required = (
        "task_id", "objective", "scope", "acceptance_criteria",
        "evidence_required", "assigned_agent_id", "assigned_resource_id",
        "lease_id", "phase", "role",
    )
    missing = [key for key in required if not data.get(key)]
    if missing:
        raise ContextAssemblyError("task contract missing required fields: " + ", ".join(missing))
    allowed = (
        "task_id", "contract_version", "role", "phase", "objective", "scope",
        "constraints", "dependencies", "acceptance_criteria", "evidence_required",
        "assigned_agent_id", "assigned_resource_id", "context_tokens", "lease_id",
    )
    return _redact({key: data[key] for key in allowed if key in data})


def _index_items(items: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = {}
    for item in items:
        if not isinstance(item, dict) or not item.get("item_id"):
            continue
        item_id = str(item["item_id"])
        if item_id in indexed:
            raise ContextAssemblyError(f"duplicate WBS item_id: {item_id}")
        indexed[item_id] = item
    return indexed


def _dependency_closure(
    target_ids: Iterable[str], items: dict[str, dict[str, Any]], max_items: int,
) -> tuple[list[str], list[str]]:
    ordered: list[str] = []
    missing: list[str] = []
    visited: set[str] = set()

    def visit(item_id: str) -> None:
        if item_id in visited:
            return
        visited.add(item_id)
        item = items.get(item_id)
        if item is None:
            missing.append(item_id)
            return
        for dependency in sorted(set(item.get("dependencies") or [])):
            visit(str(dependency))
        if len(ordered) < max_items:
            ordered.append(item_id)

    for target in target_ids:
        visit(str(target))
    return ordered, sorted(set(missing))


def _wbs_summary(item: dict[str, Any]) -> dict[str, Any]:
    fields = (
        "item_id", "module_id", "section_id", "task", "objective",
        "work_description", "expected_outcome", "status", "maturity",
        "owner_type", "owner_id", "priority", "planned_start", "planned_finish",
        "duration_days", "dependencies", "milestone", "decision", "next_action",
    )
    return _redact({key: item[key] for key in fields if key in item})


def _verified_evidence(
    records: Iterable[dict[str, Any]], task_id: str, executor_id: str,
    allowed_item_ids: set[str], limit: int,
) -> list[dict[str, Any]]:
    selected = []
    if limit == 0:
        return selected
    for record in records:
        if not isinstance(record, dict):
            continue
        if record.get("status") != "verified":
            continue
        if not record.get("verifier_id") or record.get("verifier_id") == executor_id:
            continue
        if record.get("task_id") not in (None, task_id) and record.get("item_id") not in allowed_item_ids:
            continue
        # Payload/content is intentionally excluded; only provenance metadata enters context.
        safe = {
            key: record[key] for key in (
                "evidence_id", "task_id", "item_id", "kind", "sha256",
                "reference", "verifier_id", "verified_at",
            ) if key in record
        }
        selected.append(_redact(safe))
        if len(selected) >= limit:
            break
    return selected


def assemble_task_context(
    *,
    contract: Any,
    project: dict[str, Any] | None = None,
    work_items: Iterable[dict[str, Any]] = (),
    decisions: Iterable[dict[str, Any]] = (),
    evidence: Iterable[dict[str, Any]] = (),
    recent_events: Iterable[dict[str, Any]] = (),
    max_chars: int = MAX_DEFAULT_CHARS,
    max_wbs_items: int = 40,
    max_decisions: int = 20,
    max_evidence: int = 30,
    max_events: int = 20,
) -> dict[str, Any]:
    """Build a stable task packet and return its digest and omission manifest."""
    if max_chars < 2_000 or max_chars > 250_000:
        raise ContextAssemblyError("max_chars must be between 2000 and 250000")
    if min(max_wbs_items, max_decisions, max_evidence, max_events) < 0:
        raise ContextAssemblyError("section limits cannot be negative")

    task = _contract_payload(contract)
    task_id = str(task["task_id"])
    executor_id = str(task["assigned_agent_id"])
    item_index = _index_items(work_items)
    target_ids = list(dict.fromkeys(
        [str(item_id) for item_id in (task.get("dependencies") or [])]
        + [str(item_id) for item_id in (task.get("scope") or []) if str(item_id) in item_index]
    ))
    wbs_ids, missing_dependencies = _dependency_closure(
        target_ids, item_index, max_wbs_items,
    )
    allowed_item_ids = set(wbs_ids)

    relevant_decisions = []
    decision_source = decisions if max_decisions else ()
    for decision in decision_source:
        if not isinstance(decision, dict):
            continue
        linked_item = decision.get("item_id")
        linked_task = decision.get("task_id")
        if linked_task not in (None, task_id) and linked_item not in allowed_item_ids:
            continue
        if decision.get("status") in {"rejected", "superseded", "revoked"}:
            continue
        relevant_decisions.append(_redact({
            key: decision[key] for key in (
                "decision_id", "task_id", "item_id", "title", "decision",
                "rationale", "status", "decided_by", "decided_at",
            ) if key in decision
        }))
        if len(relevant_decisions) >= max_decisions:
            break

    verified = _verified_evidence(
        evidence, task_id, executor_id, allowed_item_ids, max_evidence,
    )
    events = []
    event_source = recent_events if max_events else ()
    for event in event_source:
        if not isinstance(event, dict):
            continue
        if event.get("task_id") not in (None, task_id) and event.get("item_id") not in allowed_item_ids:
            continue
        events.append(_redact({
            key: event[key] for key in (
                "event_id", "event_type", "task_id", "item_id", "summary",
                "actor_type", "actor_id", "created_at",
            ) if key in event
        }))
        if len(events) >= max_events:
            break

    packet = {
        "schema_version": 1,
        "assembly_policy": "explicit_records_only; verified_evidence_only; deterministic_order",
        "project": _redact({
            key: value for key, value in (project or {}).items()
            if key in {"project_id", "name", "objective", "status", "approved_scope"}
        }),
        "task_contract": task,
        "wbs_context": [_wbs_summary(item_index[item_id]) for item_id in wbs_ids],
        "decisions": relevant_decisions,
        "verified_evidence": verified,
        "recent_activity": events,
        "omissions": {
            "missing_dependency_ids": missing_dependencies,
            "wbs_items_truncated": max(0, len(target_ids) - len(wbs_ids)),
            "unverified_evidence_included": False,
            "evidence_payload_included": False,
        },
    }

    # Deterministically trim low-priority context. Never truncate the task contract.
    serialized = _json(packet)
    while len(serialized) > max_chars and packet["recent_activity"]:
        packet["recent_activity"].pop()
        packet["omissions"]["recent_activity_trimmed"] = True
        serialized = _json(packet)
    while len(serialized) > max_chars and packet["verified_evidence"]:
        packet["verified_evidence"].pop()
        packet["omissions"]["verified_evidence_trimmed"] = True
        serialized = _json(packet)
    while len(serialized) > max_chars and packet["decisions"]:
        packet["decisions"].pop()
        packet["omissions"]["decisions_trimmed"] = True
        serialized = _json(packet)
    while len(serialized) > max_chars and packet["wbs_context"]:
        packet["wbs_context"].pop()
        packet["omissions"]["wbs_context_trimmed"] = True
        serialized = _json(packet)
    if len(serialized) > max_chars:
        raise ContextAssemblyError(
            "mandatory project/task contract exceeds max_chars; refusing lossy contract truncation"
        )

    digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    return {
        "packet": packet,
        "serialized": serialized,
        "sha256": digest,
        "character_count": len(serialized),
        "max_chars": max_chars,
    }
