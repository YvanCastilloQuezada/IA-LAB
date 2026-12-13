import pytest

from app.agent_connectors.contracts import (
    AgentIdentity, AgentObservation, AgentSession, EvidenceStatus, ObservationKind
)
from app.agent_connectors.normalizer import normalize_observation


def make_observation(data):
    agent = AgentIdentity(agent_id="agent-1", provider="generic")
    session = AgentSession(session_id="session-1", agent_id="agent-1", source_instance_id="host-1")
    return AgentObservation(
        observation_id="obs-1", kind=ObservationKind.AGENT_RESULT, agent=agent,
        session=session, occurred_at="2026-12-10T12:00:00Z",
        evidence_status=EvidenceStatus.OBSERVED, source="generic", data=data,
    )


def test_normalizer_redacts_secret_values_before_event_creation():
    event = normalize_observation(
        make_observation({"message": "done", "api_token": "must-not-leak", "nested": {"password": "x"}}),
        producer_id="p1", source_instance_id="host-1",
    )
    data = event.payload["data"]
    assert data["api_token"] == "[REDACTED]"
    assert data["nested"]["password"] == "[REDACTED]"
    assert "must-not-leak" not in repr(event.to_dict())
    assert event.payload["evidence"]["redactions"] == 2


def test_normalizer_redacts_sensitive_path_values():
    event = normalize_observation(
        make_observation({"path": "/home/user/.ssh/id_ed25519"}),
        producer_id="p1", source_instance_id="host-1",
    )
    assert event.payload["data"]["path"] == "[REDACTED]"


def test_normalizer_rejects_non_json_values():
    with pytest.raises(ValueError):
        normalize_observation(
            make_observation({"bad": object()}), producer_id="p1", source_instance_id="host-1"
        )


def test_normalizer_enforces_sanitized_size_limit():
    with pytest.raises(ValueError):
        normalize_observation(
            make_observation({"text": "x" * 2000}), producer_id="p1",
            source_instance_id="host-1", max_evidence_bytes=100,
        )


def test_event_identity_changes_when_sanitized_evidence_changes():
    first = normalize_observation(
        make_observation({"result": "A"}), producer_id="p1", source_instance_id="host-1"
    )
    second = normalize_observation(
        make_observation({"result": "B"}), producer_id="p1", source_instance_id="host-1"
    )
    assert first.event_id != second.event_id
