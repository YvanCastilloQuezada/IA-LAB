# IA-LAB Project Director — Master Plan

**Status:** Architecture baseline for implementation planning  
**Canonical code line:** `work/lo06-observation-schedule-reconciliation`  
**Governance development branch:** `feat/project-director-governance-v1`

## 1. Product definition

Project Director (PD) is IA-LAB's deterministic project direction and governance control plane. It maintains the authoritative project/product state, converts objectives into governed work, coordinates specialist and resource assignment, observes execution through explicit instrumentation, verifies evidence, manages deviations, and escalates decisions according to risk.

PD is not a chatbot, a single autonomous agent, or merely a task-management screen.

## 2. Architectural decisions

1. PD governance runs as deterministic CPU/RAM services and remains functional without model inference or GPU availability.
2. Five engines are modular responsibilities inside one control plane initially, not five mandatory microservices:
   - Project Intelligence Engine.
   - Planning Engine.
   - Agent & Resource Scheduler.
   - Evidence & Quality Engine.
   - Recovery & Adaptation Engine.
3. Human Control Cockpit is the owner-facing decision and oversight interface.
4. Plane A (governance) is protected from Plane B (construction/execution).
5. Product lifecycle state is separate from task execution state.
6. WBS, approved decisions, evidence, and policy are authoritative structured records. Semantic/RAG retrieval is advisory and cannot override them.
7. Start with SQLite, additive migrations, transactional persistence, append-only event records, and snapshots. Do not introduce distributed services or full event sourcing without measured need.
8. Each GPU is scheduled independently by stable physical identity. Never pool VRAM across devices.
9. Begin with one slot per model/runtime configuration. Increase concurrency only after representative benchmarks.
10. SREO remains a separate IA-LAB capability, governed through PD contracts rather than embedded in PD core.

## 3. Existing implementation baseline

The current Project Director implementation is an evolution of the former Project Memory capability. Product-facing naming is Project Director; historical API/table names may remain for compatibility until a separately tested migration is justified.

The canonical architecture document and current source indicate existing foundations:
- SQLite-backed project work-item registry and idempotent canonical seeding.
- GET/PUT work-item API and before/after task history.
- WBS planning fields including objective, expected outcome, acceptance criteria, maturity, owner, priority, planned/actual dates, duration, dependencies, and milestone.
- Append-only activity-event ingestion and WBS-linked activity query with bounded pagination.
- CPM schedule calculation with explicit completeness checks.
- Immutable schedule baselines with SHA-256 integrity verification.
- Baseline variance reporting.
- Immutable recommendation-only schedule replan proposals and one-shot approval/rejection records.
- Project Director workspace sections for WBS, schedule, activity, resources, decisions, evidence, and continuity.
- Agent connector evidence sanitization/classification helpers and observation inbox/outbox capabilities in the broader integration line.

These are implementation foundations, not proof that all planned capabilities are operational in deployment. See `docs/architecture/PD-GAP-REGISTER.md`.

## 4. Target architecture

### 4.1 Project Intelligence Engine
Maintains project/product/module identity, objectives, requirements, lifecycle state, dependencies, decisions, constraints, risks, and authoritative project status.

### 4.2 Planning Engine
Maintains WBS hierarchy, task contracts, milestones, dependencies, estimates, schedule, baselines, critical path, and controlled replanning.

### 4.3 Agent & Resource Scheduler
Maintains specialist profiles, agent/session identity, model/runtime capabilities, task eligibility, queueing, leases, heartbeats, timeouts, and measured resource availability. Assignment must be policy-driven and explainable.

### 4.4 Evidence & Quality Engine
Maintains artifact identity, source provenance, test runs, verification results, acceptance criteria, independent review, acceptance records, and release evidence. Hashes are integrity metadata, not correctness scores.

### 4.5 Recovery & Adaptation Engine
Maintains failure classification, bounded retry policy, checkpoints, idempotency, cancellation, recovery proposals, replan recommendations, and audit records.

### 4.6 Human Control Cockpit
Shows project state, milestones, blockers, risks, deviations, pending decisions, impact, urgency, reversibility, delay cost, and estimated decision cost. It groups low-impact actions only under explicit pre-authorized policy.

## 5. Product and task state models

Product lifecycle (initial target):
- `discovery`
- `planning`
- `construction`
- `validation`
- `released`
- `maintenance`
- `retired`

Task execution state (initial target):
- `queued`
- `ready`
- `assigned`
- `running`
- `blocked`
- `submitted`
- `verifying`
- `accepted`
- `rejected`
- `retry_pending`
- `failed`
- `cancelled`
- `expired`

Evidence state (initial target):
- `missing`
- `collected`
- `verifying`
- `verified`
- `rejected`
- `partial`
- `invalid`

Acceptance and release are separate authorization records/transitions. These are target domain states; implementation must validate transition rules and preserve compatibility with current status values through additive migration.

## 6. Delivery phases and gates

### PD-F0 — Repository and implementation reconciliation
- Inventory all relevant branches/worktrees and canonical commits.
- Identify local-only changes and untracked artifacts.
- Map source files, APIs, tables, UI views, tests, and deployment configuration to PD capabilities.
- Preserve all uncommitted work; no broad staging, reset, clean, or deletion.
- Produce baseline and gap register.

**Exit gate:** exact baseline, provenance, and disposition for every relevant line of work.

### PD-F1 — Governance constitution and protected core
- Publish governance constitution.
- Define Plane A/Plane B boundaries.
- Define authorization matrix and policy enforcement.
- Define product lifecycle and task/evidence state transition contracts.
- Add migration strategy and protected-core test plan.

**Exit gate:** invalid transitions and unauthorized state/policy changes are rejected by deterministic code and covered by tests.

### PD-F2 — Project Intelligence and product lifecycle
- First-class product/project registry.
- Product lifecycle state independent of WBS task state.
- Decision registry with rationale, alternatives, owner, timestamp, and one-shot or superseding decision semantics.
- Dependency and risk registry.

**Exit gate:** Director can identify product state and block incompatible work assignment.

### PD-F3 — Planning and task contracts
- First-class WBS parent/child hierarchy and stable IDs.
- Task contract schema: objective, scope, inputs, output, acceptance criteria, allowed tools, permissions, resource requirements, deadline, and rollback/checkpoint expectations.
- Dependency validation and schedule integrity.
- Resource-aware planning interfaces.

**Exit gate:** objectives become executable, dependency-valid work contracts with explicit acceptance criteria.

### PD-F4 — Evidence and quality
- Evidence Ledger linking task, artifact, source, commit, model/runtime/prompt version, command, test result, timestamps, hashes, and reviewer.
- Separate claim, submission, verification, acceptance, and release.
- Independent QA policy for high-risk work.
- GitHub/CI/test adapters with provenance and freshness.
- Evidence redaction and retention policies.

**Exit gate:** a deliverable cannot be verified or accepted through agent self-report alone.

### PD-F5 — Agent and resource scheduling
- Specialist profile registry; instantiate profiles on demand, not permanent agent processes.
- Agent/session/process/runtime/model identity contracts.
- Resource telemetry per physical GPU UUID plus CPU/RAM.
- Queue, lease, heartbeat, timeout, cancellation, and concurrency policy.
- Benchmark-driven model selection and resource allocation.

**Exit gate:** assignments are reproducible and use current measured resource evidence; PD remains functional with inference stopped.

### PD-F6 — Context Assembly and project memory
- Deterministic retrieval of WBS, task contract, approved decisions, relevant source paths, dependencies, tests, and prior evidence.
- Provenance, version, and hash for each context item.
- Semantic retrieval as a supplemental recall mechanism only.
- Context budgets and relevance policy.

**Exit gate:** each execution can reconstruct the exact context package and its authority/provenance.

### PD-F7 — Recovery and adaptation
- Explicit state transitions, idempotency, retry budget, leases, heartbeats, timeout, cancellation, and checkpoint contracts.
- Failure classification and bounded retries.
- Recovery proposals preserve original work and evidence.
- Replanning does not silently mutate approved baselines or product scope.

**Exit gate:** interrupted and failed tasks recover without duplicate side effects or evidence loss.

### PD-F8 — Human Control Cockpit
- Decision queue sorted by impact, risk, urgency, reversibility, and delay cost.
- Decision-cost accounting (human time and compute/tokens where measured).
- Grouping of low-risk decisions only under pre-approved policies.
- High-impact and protected-core approvals.

**Exit gate:** human authority is preserved without requiring manual approval for every trivial operation.

### PD-F9 — Integrated pilot and release
- End-to-end project pilot.
- Test loss of inference/GPU, service restart, interrupted task, invalid evidence, unauthorized change, and database restore.
- Regression and security verification.
- Operational documentation and release package.

**Exit gate:** all critical acceptance criteria have reproducible evidence and known limitations are disclosed.

## 7. Release acceptance principles

- No green without evidence.
- UI presence is not implementation evidence.
- API success is not proof of end-to-end operation.
- A passing test suite is scoped to the tested behavior and commit.
- No automatic merge, release, destructive recovery, or protected-core mutation.
- Backups require a successful restore test.
- All product lifecycle, task lifecycle, evidence lifecycle, acceptance, and release states remain distinct.
- A model cannot approve its own work.
- The Director must retain deterministic control during model/GPU outages.

## 8. Immediate execution order

1. Complete PD-F0 inventory across local worktrees and remote branches.
2. Reconcile and verify the Project Director architecture against current code/tests.
3. Define exact database migrations and API compatibility.
4. Implement product lifecycle and policy/state transition contracts.
5. Implement the unified Evidence Ledger.
6. Add scheduler contracts and telemetry-backed resource eligibility.
7. Add deterministic Context Assembly.
8. Add recovery and owner decision cockpit.
9. Run integrated pilot and release gates.

This plan is a controlled evolution of existing IA-LAB work. It does not authorize replacing the current Project Director implementation with a new parallel system.
