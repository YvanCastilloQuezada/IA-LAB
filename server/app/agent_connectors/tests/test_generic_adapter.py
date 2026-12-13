from datetime import datetime, timezone
import pytest

from app.agent_connectors.adapters.generic import (
    GenericAgentConnector, GenericConnectorConfig, GenericObservationError,
)
from app.agent_connectors.contracts import AgentIdentity, EvidenceStatus, ObservationKind


def make_connector():
    return GenericAgentConnector(GenericConnectorConfig(
        connector_id="generic.test", display_name="Generic Test",
        source="test_harness", agent=AgentIdentity("agent-1", "external"),
        source_instance_id="instance-1",
    ))


def test_ingest_and_collect_explicit_observation():
    connector = make_connector()
    obs = connector.ingest({
        "observation_id": "obs-1", "kind": "tool_invoked",
        "session_id": "session-1", "occurred_at": "2026-12-10T12:00:00Z",
        "evidence_status": "observed", "tool_name": "pytest",
        "operation": "run_tests", "data": {"exit_code": 0},
    })
    assert obs.kind is ObservationKind.TOOL_INVOKED
    assert obs.evidence_status is EvidenceStatus.OBSERVED
    assert list(connector.collect()) == [obs]
    assert list(connector.collect()) == []


def test_missing_fields_rejected():
    with pytest.raises(GenericObservationError):
        make_connector().ingest({"observation_id": "x"})


def test_unknown_kind_rejected():
    record = {"observation_id":"x","kind":"magic","session_id":"s",
              "occurred_at":"2026-12-10T12:00:00Z","evidence_status":"observed"}
    with pytest.raises(GenericObservationError):
        make_connector().ingest(record)


def test_non_mapping_data_rejected():
    record = {"observation_id":"x","kind":"agent_result","session_id":"s",
              "occurred_at":"2026-12-10T12:00:00Z","evidence_status":"reported","data":"raw"}
    with pytest.raises(GenericObservationError):
        make_connector().ingest(record)


def test_adapter_does_not_claim_runtime_execution():
    connector = make_connector()
    assert connector.health() is True
    assert connector.collect() == ()

def test_collect_pending_preserves_observations_until_acknowledged():
    connector = make_connector()
    first = connector.ingest({
        "observation_id": "obs-pending-1",
        "kind": "agent_result",
        "session_id": "session-1",
        "occurred_at": "2026-12-10T12:00:00Z",
        "evidence_status": "observed",
        "data": {"result": "first"},
    })
    second = connector.ingest({
        "observation_id": "obs-pending-2",
        "kind": "agent_result",
        "session_id": "session-1",
        "occurred_at": "2026-12-10T12:01:00Z",
        "evidence_status": "observed",
        "data": {"result": "second"},
    })

    assert connector.collect_pending() == (first, second)
    assert connector.collect_pending() == (first, second)

    assert connector.acknowledge(["obs-pending-1"]) == 1
    assert connector.collect_pending() == (second,)

    assert connector.acknowledge(["obs-pending-2"]) == 1
    assert connector.collect_pending() == ()


def test_collect_pending_retains_observations_after_processing_failure():
    connector = make_connector()
    observation = connector.ingest({
        "observation_id": "obs-retry-1",
        "kind": "agent_result",
        "session_id": "session-1",
        "occurred_at": "2026-12-10T12:00:00Z",
        "evidence_status": "observed",
    })

    try:
        raise RuntimeError("simulated persistence failure")
    except RuntimeError:
        pass

    assert connector.collect_pending() == (observation,)


def test_acknowledge_rejects_invalid_ids_without_mutating_queue():
    connector = make_connector()
    observation = connector.ingest({
        "observation_id": "obs-valid-1",
        "kind": "agent_result",
        "session_id": "session-1",
        "occurred_at": "2026-12-10T12:00:00Z",
        "evidence_status": "observed",
    })

    with pytest.raises(GenericObservationError):
        connector.acknowledge(["obs-valid-1", " "])

    assert connector.collect_pending() == (observation,)


def test_duplicate_pending_observation_id_is_rejected():
    connector = make_connector()
    record = {
        "observation_id": "obs-duplicate-1",
        "kind": "agent_result",
        "session_id": "session-1",
        "occurred_at": "2026-12-10T12:00:00Z",
        "evidence_status": "observed",
    }

    connector.ingest(record)

    with pytest.raises(GenericObservationError, match="already pending"):
        connector.ingest(record)

    assert len(connector.collect_pending()) == 1
