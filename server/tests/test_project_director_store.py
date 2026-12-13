from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest

from app.project_director_team import (
    Role, RoleLease, ResourceKind, ResourceProfile, TaskContract, WorkPhase,
)
from app.project_director_store import ProjectDirectorStore, SchedulerStoreError


def fixture_pair(task_id: str, agent_id: str = "agent-a"):
    resource = ResourceProfile(
        "cpu-test", ResourceKind.CPU, None, 8192, 1, True,
        frozenset({"deterministic"}),
    )
    lease = RoleLease(
        lease_id=f"lease-{task_id}", role=Role.BACKEND_DEVELOPER,
        resource_id=resource.resource_id, model_id=None, task_id=task_id,
        context_tokens=4096, issued_for_phase=WorkPhase.IMPLEMENTATION,
    )
    contract = TaskContract(
        task_id=task_id, role=Role.BACKEND_DEVELOPER,
        objective="Implement isolated unit", scope=("server/app/example.py",),
        constraints=("No control-plane writes",), dependencies=(),
        acceptance_criteria=("Tests pass",), evidence_required=("pytest log",),
        phase=WorkPhase.IMPLEMENTATION, assigned_agent_id=agent_id,
        assigned_resource_id=resource.resource_id, context_tokens=4096,
        lease_id=lease.lease_id,
    )
    return contract, lease, resource


def test_acquire_persists_contract_lease_and_event(tmp_path):
    store = ProjectDirectorStore(tmp_path / "pd.sqlite3")
    contract, lease, resource = fixture_pair("task-1")
    result = store.acquire(contract, lease, resource)

    assert result["status"] == "active"
    assert store.get_contract("task-1")["objective"] == "Implement isolated unit"
    assert store.get_lease(lease.lease_id)["agent_id"] == "agent-a"
    assert [e["event_type"] for e in store.list_events(lease.lease_id)] == ["lease_acquired"]


def test_capacity_is_enforced_until_release(tmp_path):
    store = ProjectDirectorStore(tmp_path / "pd.sqlite3")
    c1, l1, resource = fixture_pair("task-1")
    c2, l2, _ = fixture_pair("task-2", "agent-b")
    store.acquire(c1, l1, resource)

    with pytest.raises(SchedulerStoreError, match="capacity exhausted"):
        store.acquire(c2, l2, resource)

    store.release(l1.lease_id, "agent-a")
    assert store.get_lease(l1.lease_id)["status"] == "released"
    assert store.acquire(c2, l2, resource)["status"] == "active"


def test_capacity_allocation_is_serialized_between_threads(tmp_path):
    store = ProjectDirectorStore(tmp_path / "pd.sqlite3")
    pairs = [fixture_pair("task-a", "agent-a"), fixture_pair("task-b", "agent-b")]

    def attempt(pair):
        contract, lease, resource = pair
        try:
            store.acquire(contract, lease, resource)
            return "acquired"
        except SchedulerStoreError as exc:
            return str(exc)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, pairs))

    assert results.count("acquired") == 1
    assert results.count("resource capacity exhausted") == 1


def test_expired_lease_is_reclaimed_atomically(tmp_path):
    store = ProjectDirectorStore(tmp_path / "pd.sqlite3")
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    c1, l1, resource = fixture_pair("task-1")
    c2, l2, _ = fixture_pair("task-2", "agent-b")
    store.acquire(c1, l1, resource, ttl_seconds=15, now=t0)

    result = store.acquire(c2, l2, resource, now=t0 + timedelta(seconds=16))
    assert result["status"] == "active"
    assert store.get_lease(l1.lease_id)["status"] == "expired"


def test_heartbeat_requires_owner_and_extends_expiry(tmp_path):
    store = ProjectDirectorStore(tmp_path / "pd.sqlite3")
    contract, lease, resource = fixture_pair("task-1")
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    store.acquire(contract, lease, resource, now=t0)

    with pytest.raises(SchedulerStoreError, match="owner mismatch"):
        store.heartbeat(lease.lease_id, "intruder", now=t0)

    expiry = store.heartbeat(lease.lease_id, "agent-a", now=t0 + timedelta(seconds=10))
    assert expiry == (t0 + timedelta(seconds=310)).isoformat()
    assert len(store.list_events(lease.lease_id)) == 2


def test_expired_lease_cannot_be_renewed(tmp_path):
    store = ProjectDirectorStore(tmp_path / "pd.sqlite3")
    contract, lease, resource = fixture_pair("task-1")
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    store.acquire(contract, lease, resource, ttl_seconds=15, now=t0)

    with pytest.raises(SchedulerStoreError, match="not active"):
        store.heartbeat(lease.lease_id, "agent-a", now=t0 + timedelta(seconds=16))


def test_duplicate_task_contract_does_not_create_second_lease(tmp_path):
    store = ProjectDirectorStore(tmp_path / "pd.sqlite3")
    contract, lease, resource = fixture_pair("task-1")
    store.acquire(contract, lease, resource)

    with pytest.raises(SchedulerStoreError, match="already has"):
        store.acquire(contract, lease, resource)

    assert len(store.list_events(lease.lease_id)) == 1


def test_release_requires_lease_owner(tmp_path):
    store = ProjectDirectorStore(tmp_path / "pd.sqlite3")
    contract, lease, resource = fixture_pair("task-1")
    store.acquire(contract, lease, resource)

    with pytest.raises(SchedulerStoreError, match="owner mismatch"):
        store.release(lease.lease_id, "intruder")

    assert store.get_lease(lease.lease_id)["status"] == "active"
