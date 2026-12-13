# Project Director — Persistent Scheduler Store

## Purpose

This increment adds durable SQLite storage for issued task contracts and resource
leases. It closes the gap between resource eligibility and actual slot reservation.

The store is intentionally independent from FastAPI and model runtimes. It can be
used by a future scheduler service without importing or starting an inference engine.

## Persistence

The store uses the same SQLite file selected by `IA_LAB_MEMORY_DB` as Project
Memory. If the variable is unset, it uses the existing server data directory.
It creates additive, namespaced tables:

- `pd_task_contracts`: immutable JSON snapshot of each issued task contract.
- `pd_resource_leases`: resource, agent owner, lifecycle, heartbeat and expiry.
- `pd_scheduler_events`: append-only acquisition, heartbeat, release and expiry
  events.

It does not alter Project Memory's existing tables or baseline data.

## Allocation invariants

1. Every allocation runs under SQLite `BEGIN IMMEDIATE`.
2. Expired leases for the requested resource are marked expired before capacity is
   counted.
3. Active leases cannot exceed the resource profile's `max_concurrent_slots`.
4. A task can have only one active lease.
5. A task contract and its lease must agree on task, lease and resource identifiers.
6. Only the assigned agent can heartbeat or release its lease.
7. Heartbeats cannot revive expired or released leases.
8. TTL is bounded from 15 seconds to 24 hours.
9. Failed allocations roll back the contract insert and event writes.
10. Lease history is retained; release and expiry do not delete rows.

## Current public service surface

- `ProjectDirectorStore.acquire(contract, lease, resource, ttl_seconds=300)`
- `ProjectDirectorStore.heartbeat(lease_id, agent_id, ttl_seconds=300)`
- `ProjectDirectorStore.release(lease_id, agent_id)`
- `ProjectDirectorStore.get_lease(lease_id)`
- `ProjectDirectorStore.get_contract(task_id)`
- `ProjectDirectorStore.list_events(lease_id)`

## Explicit non-capabilities

This increment does **not**:

- launch a model, subprocess, container, or coding agent;
- enforce filesystem, shell, network, GPU, or tool permissions;
- authenticate API callers;
- verify submitted code or evidence;
- accept tasks, approve releases, or modify WBS/baselines;
- expose HTTP endpoints or connect the scheduler to the cockpit.

The role's `allowed_tools` and `write_scopes` remain descriptive metadata until a
separate execution gateway enforces them. The Project Director must not expose its
control-plane write authority to an LLM agent.

## Validation

The focused suite is `tests/test_project_director_store.py`. It covers persistence,
slot exhaustion, concurrent allocation, expiry reclamation, heartbeat ownership,
duplicate task protection and release ownership.

A local test run is required before treating this increment as validated. No CI
workflow is required or triggered by this change.
