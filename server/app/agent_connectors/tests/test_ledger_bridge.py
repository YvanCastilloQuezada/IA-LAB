import pytest

from app.agent_connectors.contracts import (
    AgentIdentity, AgentObservation, AgentSession, EvidenceStatus, ObservationKind
)
from app.agent_connectors.normalizer import normalize_observation
from app.agent_connectors.ledger_bridge import AgentEventLedgerBridge, LedgerBridgeError


class FakeOutbox:
    def __init__(self):
        self.rows = {}

    def enqueue(self, *, producer_id, idempotency_key, event):
        fingerprint = repr(sorted(event.items()))
        old = self.rows.get((producer_id, idempotency_key))
        if old is not None and old != fingerprint:
            return {"status": "conflict"}
        if old is not None:
            return {"status": "duplicate"}
        self.rows[(producer_id, idempotency_key)] = fingerprint
        return {"status": "queued"}


def make_event(data=None):
    agent = AgentIdentity(agent_id="agent-1", provider="generic")
    session = AgentSession(session_id="session-1", agent_id="agent-1", source_instance_id="host-1")
    observation = AgentObservation(
        observation_id="obs-1", kind=ObservationKind.AGENT_RESULT, agent=agent,
        session=session, occurred_at="2026-12-10T12:00:00Z",
        evidence_status=EvidenceStatus.OBSERVED, source="generic",
        data=data or {"result": "ok"},
    )
    return normalize_observation(observation, producer_id="p1", source_instance_id="host-1")


def test_bridge_enqueues_normalized_event_to_outbox_contract():
    sink = FakeOutbox()
    receipt = AgentEventLedgerBridge(sink).enqueue(make_event())
    assert receipt.status == "queued"
    assert receipt.event_id


def test_bridge_replay_keeps_same_idempotency_key():
    sink = FakeOutbox()
    bridge = AgentEventLedgerBridge(sink)
    first = bridge.enqueue(make_event())
    second = bridge.enqueue(make_event())
    assert first.idempotency_key == second.idempotency_key
    assert first.status == "queued"
    assert second.status == "duplicate"


def test_bridge_rejects_invalid_sink():
    with pytest.raises(LedgerBridgeError):
        AgentEventLedgerBridge(object())


def test_bridge_rejects_oversized_event():
    event = make_event({"large": "x" * 5000})
    with pytest.raises((LedgerBridgeError, ValueError)):
        AgentEventLedgerBridge(FakeOutbox(), max_event_bytes=100).enqueue(event)


def test_bridge_never_leaks_secret_even_if_payload_is_modified():
    event = make_event({"result": "ok"})
    # Simulate an unsafe event object supplied at the boundary.
    object.__setattr__(event, "payload", {"api_token": "top-secret"})
    sink = FakeOutbox()
    AgentEventLedgerBridge(sink).enqueue(event)
    stored = next(iter(sink.rows.values()))
    assert "top-secret" not in stored


@pytest.mark.parametrize("receipt", [None, {}, {"status": "recorded"}, {"status": "unknown"}])
def test_bridge_rejects_invalid_sink_receipts(receipt):
    class InvalidReceiptSink:
        def enqueue(self, **kwargs):
            return receipt

    with pytest.raises(LedgerBridgeError):
        AgentEventLedgerBridge(InvalidReceiptSink()).enqueue(make_event())
