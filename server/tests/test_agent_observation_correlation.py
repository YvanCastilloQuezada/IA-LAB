from __future__ import annotations

import pytest

from app.agent_connectors.contracts import (
    AgentIdentity,
    AgentObservation,
    AgentSession,
    EvidenceStatus,
    ObservationKind,
)
from app.agent_connectors.normalizer import normalize_observation
from app.agent_connectors.sqlite_sink import SQLiteActivityEventSink


class CapturingOutbox:
    def __init__(self):
        self.event = None

    def enqueue(self, event, *, producer_id, idempotency_key):
        self.event = event
        return {"status": "queued", "event_id": "evt-1", "outbox_id": "out-1"}


def make_observation(**overrides):
    values = {
        "observation_id": "obs-1",
        "kind": ObservationKind.TOOL_COMPLETED,
        "agent": AgentIdentity(agent_id="agent-a", provider="test-provider"),
        "session": AgentSession(
            session_id="session-a",
            agent_id="agent-a",
            source_instance_id="instance-a",
        ),
        "occurred_at": "2026-12-11T12:00:00Z",
        "evidence_status": EvidenceStatus.OBSERVED,
        "source": "test-connector",
        "instruction_id": "instruction-a",
        "tool_name": "pytest",
        "tool_invocation_id": "invoke-a",
        "work_item_id": "IA-LAB-WBS-001",
        "correlation_id": "corr-a",
        "parent_event_id": "12345678-1234-1234-1234-123456789012",
        "runtime_id": "runtime-a",
        "model_id": "model-a",
        "process_pid": 4321,
        "gpu_uuid": "GPU-test-uuid",
        "repository": "YvanCastilloQuezada/IA-LAB",
        "branch": "work/lo03-correlation-contract",
        "git_head": "a" * 40,
        "file_path": "server/app/example.py",
        "change_kind": "modified",
        "before_sha256": "b" * 64,
        "after_sha256": "c" * 64,
        "data": {"result": "passed", "api_token": "must-not-survive"},
    }
    values.update(overrides)
    return AgentObservation(**values)


def test_normalizer_preserves_optional_correlation_without_inference():
    event = normalize_observation(
        make_observation(work_item_id=None, runtime_id=None, process_pid=None),
        producer_id="producer-a",
        source_instance_id="instance-a",
    )
    assert event.work_item_id is None
    assert event.runtime_id is None
    assert event.process_pid is None
    assert event.correlation_id == "corr-a"


def test_normalizer_redacts_evidence_before_sink_persistence():
    event = normalize_observation(
        make_observation(),
        producer_id="producer-a",
        source_instance_id="instance-a",
    )
    assert event.payload["data"]["api_token"] == "[REDACTED]"
    assert event.payload["evidence"]["redactions"] == 1


def test_sqlite_sink_propagates_v2_correlation_and_evidence_metadata():
    outbox = CapturingOutbox()
    event = normalize_observation(
        make_observation(),
        producer_id="producer-a",
        source_instance_id="instance-a",
    ).to_dict()

    receipt = SQLiteActivityEventSink(outbox=outbox).enqueue(
        producer_id="producer-a",
        idempotency_key="idempotency-a",
        event=event,
    )

    stored = outbox.event.model_dump()
    assert receipt["status"] == "queued"
    assert stored["work_item_id"] == "IA-LAB-WBS-001"
    assert stored["correlation_id"] == "corr-a"
    assert stored["parent_event_id"] == "12345678-1234-1234-1234-123456789012"
    assert stored["tool_invocation_id"] == "invoke-a"
    assert stored["runtime_id"] == "runtime-a"
    assert stored["model_id"] == "model-a"
    assert stored["process_pid"] == 4321
    assert stored["gpu_uuid"] == "GPU-test-uuid"
    assert stored["repository"] == "YvanCastilloQuezada/IA-LAB"
    assert stored["git_head"] == "a" * 40
    assert stored["file_path"] == "server/app/example.py"
    assert stored["before_sha256"] == "b" * 64
    assert stored["after_sha256"] == "c" * 64
    assert stored["redaction_status"] == "redacted"
    assert stored["payload"]["data"]["api_token"] == "[REDACTED]"


def test_sqlite_sink_persists_correlation_metadata_end_to_end(tmp_path):
    from app.local_observer_outbox import SQLiteEventOutbox

    outbox = SQLiteEventOutbox(tmp_path / "lo03-outbox.sqlite3")
    event = normalize_observation(
        make_observation(),
        producer_id="producer-a",
        source_instance_id="instance-a",
    ).to_dict()

    receipt = SQLiteActivityEventSink(outbox=outbox).enqueue(
        producer_id="producer-a",
        idempotency_key="idempotency-sqlite-a",
        event=event,
    )

    assert receipt["status"] == "queued"
    pending = outbox.list_pending()
    assert len(pending) == 1
    stored = pending[0]["event"]

    assert pending[0]["producer_id"] == "producer-a"
    assert pending[0]["idempotency_key"] == "idempotency-sqlite-a"
    assert pending[0]["status"] == "pending"
    assert stored["work_item_id"] == "IA-LAB-WBS-001"
    assert stored["correlation_id"] == "corr-a"
    assert stored["parent_event_id"] == "12345678-1234-1234-1234-123456789012"
    assert stored["tool_invocation_id"] == "invoke-a"
    assert stored["runtime_id"] == "runtime-a"
    assert stored["model_id"] == "model-a"
    assert stored["process_pid"] == 4321
    assert stored["gpu_uuid"] == "GPU-test-uuid"
    assert stored["repository"] == "YvanCastilloQuezada/IA-LAB"
    assert stored["branch"] == "work/lo03-correlation-contract"
    assert stored["git_head"] == "a" * 40
    assert stored["file_path"] == "server/app/example.py"
    assert stored["before_sha256"] == "b" * 64
    assert stored["after_sha256"] == "c" * 64
    assert stored["redaction_status"] == "redacted"
    assert stored["payload"]["data"]["api_token"] == "[REDACTED]"



def test_sqlite_sink_rejects_tampered_evidence_digest():
    event = normalize_observation(
        make_observation(),
        producer_id="producer-a",
        source_instance_id="instance-a",
    ).to_dict()
    event["payload"]["evidence"]["canonical_sha256"] = "0" * 64

    with pytest.raises(ValueError, match="digest does not match"):
        SQLiteActivityEventSink(outbox=CapturingOutbox()).enqueue(
            producer_id="producer-a",
            idempotency_key="idempotency-tampered",
            event=event,
        )


def test_sqlite_sink_does_not_assert_sanitization_for_missing_evidence_envelope():
    event = normalize_observation(
        make_observation(),
        producer_id="producer-a",
        source_instance_id="instance-a",
    ).to_dict()
    event["payload"].pop("evidence")

    outbox = CapturingOutbox()
    receipt = SQLiteActivityEventSink(outbox=outbox).enqueue(
        producer_id="producer-a",
        idempotency_key="idempotency-no-evidence",
        event=event,
    )

    assert receipt["status"] == "queued"
    assert outbox.event.redaction_status == "not_assessed"


def test_sqlite_sink_rejects_incomplete_evidence_envelope():
    event = normalize_observation(
        make_observation(),
        producer_id="producer-a",
        source_instance_id="instance-a",
    ).to_dict()
    event["payload"]["evidence"] = {"status": "observed", "redactions": 0}

    with pytest.raises(ValueError, match="evidence envelope is incomplete"):
        SQLiteActivityEventSink(outbox=CapturingOutbox()).enqueue(
            producer_id="producer-a",
            idempotency_key="idempotency-incomplete-evidence",
            event=event,
        )
