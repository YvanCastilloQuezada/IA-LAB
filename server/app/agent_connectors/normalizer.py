"""Deterministic, security-enforcing normalization for LO-03 agent observations."""
from __future__ import annotations

import hashlib
import json
from typing import Any

from .contracts import AgentObservation, NormalizedAgentEvent
from .evidence import sanitize_evidence


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def normalize_observation(
    observation: AgentObservation,
    *,
    producer_id: str,
    source_instance_id: str,
    max_evidence_bytes: int = 16 * 1024,
) -> NormalizedAgentEvent:
    if not producer_id or producer_id != producer_id.strip():
        raise ValueError("producer_id is required and must not have outer whitespace")
    if not source_instance_id or source_instance_id != source_instance_id.strip():
        raise ValueError("source_instance_id is required and must not have outer whitespace")
    if source_instance_id != observation.session.source_instance_id:
        raise ValueError("source_instance_id must match the originating agent session")

    # Security boundary: sanitize before constructing the normalized event or its hash.
    safe = sanitize_evidence(
        dict(observation.data),
        evidence_status=observation.evidence_status,
        max_bytes=max_evidence_bytes,
    )

    material = {
        "observation_id": observation.observation_id,
        "kind": observation.kind.value,
        "agent_id": observation.agent.agent_id,
        "session_id": observation.session.session_id,
        "source": observation.source,
        "evidence_sha256": safe.canonical_sha256,
    }
    event_id = hashlib.sha256(_canonical_json(material).encode("utf-8")).hexdigest()
    summary = f"{observation.agent.agent_id}: {observation.kind.value}"
    payload = {
        "connector_observation_id": observation.observation_id,
        "provider": observation.agent.provider,
        "agent_version": observation.agent.version,
        "agent_display_name": observation.agent.display_name,
        "connector_source": observation.source,
        "data": safe.data,
        "evidence": {
            "redactions": safe.redactions,
            "canonical_sha256": safe.canonical_sha256,
            "byte_length": safe.byte_length,
            "status": safe.evidence_status,
        },
    }
    return NormalizedAgentEvent(
        schema_version="IA-LAB-AGENT-EVENT-1",
        event_id=event_id,
        event_type=f"agent_{observation.kind.value}",
        occurred_at=observation.occurred_at,
        producer_id=producer_id,
        source_instance_id=source_instance_id,
        agent_id=observation.agent.agent_id,
        session_id=observation.session.session_id,
        evidence_status=safe.evidence_status,
        source=observation.source,
        summary=summary,
        instruction_id=observation.instruction_id,
        tool_name=observation.tool_name,
        operation=observation.operation,
        result_status=observation.result_status,
        evidence_ref=observation.evidence_ref,
        work_item_id=observation.work_item_id,
        correlation_id=observation.correlation_id,
        parent_event_id=observation.parent_event_id,
        tool_invocation_id=observation.tool_invocation_id,
        runtime_id=observation.runtime_id,
        model_id=observation.model_id,
        process_pid=observation.process_pid,
        gpu_uuid=observation.gpu_uuid,
        repository=observation.repository,
        branch=observation.branch,
        git_head=observation.git_head,
        file_path=observation.file_path,
        change_kind=observation.change_kind,
        before_sha256=observation.before_sha256,
        after_sha256=observation.after_sha256,
        payload=payload,
    )
