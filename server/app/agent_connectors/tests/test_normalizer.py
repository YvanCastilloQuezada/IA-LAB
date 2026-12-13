from app.agent_connectors import (
    AgentIdentity, AgentObservation, AgentSession, EvidenceStatus,
    ObservationKind, normalize_observation,
)


def sample():
    return AgentObservation(
        observation_id="obs-9",
        kind=ObservationKind.AGENT_RESULT,
        agent=AgentIdentity("agent-x", "generic"),
        session=AgentSession("session-x", "agent-x", "instance-x"),
        occurred_at="2026-12-10T12:00:00Z",
        evidence_status=EvidenceStatus.REPORTED,
        source="generic_adapter",
        result_status="completed",
        data={"exit_code": 0},
    )


def test_normalization_is_deterministic():
    first = normalize_observation(sample(), producer_id="ia-lab", source_instance_id="instance-x")
    second = normalize_observation(sample(), producer_id="ia-lab", source_instance_id="instance-x")
    assert first.to_dict() == second.to_dict()
    assert first.schema_version == "IA-LAB-AGENT-EVENT-1"
    assert first.event_type == "agent_agent_result"


def test_normalization_preserves_evidence_classification():
    event = normalize_observation(sample(), producer_id="ia-lab", source_instance_id="instance-x")
    assert event.evidence_status == "reported"
    assert event.payload["data"] == {"exit_code": 0}


def test_producer_identity_is_required():
    try:
        normalize_observation(sample(), producer_id=" ", source_instance_id="instance-x")
    except ValueError as exc:
        assert "producer_id" in str(exc)
    else:
        raise AssertionError("expected producer validation")
