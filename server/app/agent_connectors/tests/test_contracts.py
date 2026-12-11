from dataclasses import FrozenInstanceError
import pytest

from app.agent_connectors import AgentIdentity, AgentObservation, AgentSession, EvidenceStatus, ObservationKind


def make_observation(**overrides):
    values = dict(
        observation_id="obs-001",
        kind=ObservationKind.TOOL_INVOKED,
        agent=AgentIdentity(agent_id="agent-a", provider="generic", display_name="Agent A"),
        session=AgentSession(session_id="session-1", agent_id="agent-a", source_instance_id="host-1"),
        occurred_at="2026-12-10T12:00:00Z",
        evidence_status=EvidenceStatus.OBSERVED,
        source="generic_adapter",
        tool_name="read_file",
        operation="read",
        data={"path": "src/main.py"},
    )
    values.update(overrides)
    return AgentObservation(**values)


def test_valid_observation_round_trips_enums():
    item = make_observation()
    data = item.to_dict()
    assert data["kind"] == "tool_invoked"
    assert data["evidence_status"] == "observed"
    assert data["agent"]["agent_id"] == "agent-a"


def test_session_must_match_agent():
    with pytest.raises(ValueError, match="must match"):
        make_observation(session=AgentSession("s", "other-agent", "host-1"))


def test_tool_observation_requires_tool_name():
    with pytest.raises(ValueError, match="tool_name"):
        make_observation(tool_name=None)


def test_identity_requires_explicit_values():
    with pytest.raises(ValueError):
        AgentIdentity(" ", "generic")


def test_contract_is_immutable():
    item = make_observation()
    with pytest.raises(FrozenInstanceError):
        item.observation_id = "changed"
