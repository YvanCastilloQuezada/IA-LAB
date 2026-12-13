# Project Director — Implementation Gap Register

**Audit basis:** remote source at `work/lo06-observation-schedule-reconciliation` commit `0a1eaafe53d7bccdbad034c007639290c66da615`, plus the local PD-T00 terminal report supplied by the owner.  
**Status:** Static repository audit; local runtime tests have not been rerun as part of this record.

## 1. Evidence boundary

This register distinguishes:
- **Present in source:** code, API, tests, or UI source exists at the audited commit.
- **Partially implemented:** a limited contract or UI exists, but the end-to-end capability is incomplete.
- **Not demonstrated:** source or runtime evidence inspected so far does not establish the capability.
- **Needs local verification:** remote source cannot prove the current local worktree, deployment, data volume, or running service state.

A source file or UI section alone is not proof of operational completion.

## 2. Capability assessment

| Capability | Audit finding | Status / next proof |
|---|---|---|
| Project work-item registry | SQLite-backed registry, idempotent seed, GET/PUT API, before/after history | Present in source; rerun focused and full tests locally |
| WBS planning fields | Objective, work description, expected outcome, acceptance criteria, maturity, owner, priority, planned/actual dates, duration, dependencies, milestone | Present in source; first-class generic parent/child model still needs verification |
| WBS activity feed | WBS-linked event query with bounded limit and ID cursor pagination; tests cover isolation and no task-state mutation | Present in source and tests |
| Activity ingestion | Append-only activity-event API and event identity/provenance fields | Partial; external chat/agent/process/filesystem producers are not all connected |
| CPM schedule | Dependency-based calculation, inclusive calendar-day duration, completeness checks, invalid dependency handling | Present in source; not resource leveling or working-day calendar |
| Immutable schedule baseline | Snapshot, SHA-256 integrity verification, explicit owner creation, excluded-item accounting | Present in source; deployment durability and restore still need proof |
| Baseline variance | Compares actual dates against frozen planned dates; does not invent completion percentage or forecasts | Present in source |
| Intelligent direction | Immutable recommendation-only proposal, direct delay triggers, downstream impact, critical-path impact, one-shot decision; approval does not apply dates | Present in source; no resource-aware candidate-date calculation |
| Schedule reconciliation LO-06 | Read-only contract for comparing explicitly linked observations to schedule windows; no inferred completion/productivity | Contract exists; inspect implementation/tests and run them before claiming operational |
| Project Director UI | Sections for WBS, schedule, activity, resources, decisions, evidence, continuity | Present in source; several sections disclose that producers/adapters are still missing |
| Evidence sanitization | Secret-key/path redaction, canonical digest, byte limit, evidence provenance classification | Helper and tests present; not a unified task-to-release Evidence Ledger |
| Agent identity and GPU attribution | Contracts and observed process/GPU correlation work exist in adjacent resource/observer code | Partial; end-to-end authenticated attribution and source coverage need tests/runtime proof |
| Product lifecycle registry | Separate product lifecycle states and policy-enforced scheduling by lifecycle | Not demonstrated in audited Project Director source |
| Task contract registry | Full executable contract with scope, inputs/outputs, permissions, resource needs, deadline, rollback expectations | Not demonstrated as a first-class governed contract |
| Unified state machine | Separate task, evidence, acceptance, and release transitions with invalid-transition enforcement | Partial; current task status validation exists, but full target lifecycle is not established |
| Unified Evidence Ledger | Task/artifact/commit/model/prompt/test/reviewer provenance and independent verification | Not demonstrated as a unified end-to-end subsystem |
| Agent & Resource Scheduler | Dynamic task-to-specialist/model/GPU assignment with queues, leases, heartbeat, timeout and measured eligibility | Not demonstrated as a complete scheduler |
| Context Assembly Engine | Reproducible context package from contracts, decisions, source paths, dependencies, tests and evidence | Not demonstrated as a complete engine |
| Recovery & Adaptation Engine | Bounded retries, idempotency, checkpoints, cancellation and recovery authorization | Partial foundations exist in observation inbox/outbox; project-task recovery remains to be built |
| Human decision cockpit | Risk-ranked decisions, grouping policies, delay cost and decision-cost accounting | Partial UI/decision foundations; full policy-backed cockpit not demonstrated |
| Protected Plane A | Technical enforcement preventing Plane B agents from changing governance rules/permissions | Not demonstrated; documentation alone is insufficient |
| Durable PD persistence | Production database on persistent storage with tested restore | Needs local deployment and restore evidence |
| GPU-independent governance | Deterministic Director available when all inference runtimes/GPUs are down | Architectural target; must be verified by isolation/failure tests |

## 3. Important implementation strengths to preserve

1. The existing Project Director is more than a task list: it already has structured project work items, event history, schedule calculation, immutable baselines, and controlled recommendation records.
2. Schedule calculations explicitly disclose incomplete inputs instead of fabricating a critical path.
3. Baseline and proposal snapshots are integrity-sealed and checked on read.
4. Schedule proposal approval does not mutate task dates or the baseline.
5. Activity ingestion is separated from task completion and does not automatically advance task state.
6. WBS activity queries use explicit work-item linkage and bounded cursor pagination.
7. Evidence helpers redact sensitive values and distinguish observed, reported, and unknown provenance.
8. Local Observer Publisher remains opt-in; its PR description states production publishing and deployment hardening are not yet authorized/verified.

## 4. Reconciliation risks

### 4.1 Branch divergence and local-only work

PD-T00 reports multiple local worktrees and a dirty `feat/local-observer-mvp` worktree, including staged source/test changes and untracked preservation/deployment artifacts. These must not be discarded or broadly staged.

The local worktree commit `eec31bc995d9f9cd07d89f6ebbf41f5c39092aa1` was not available as a compare endpoint in the inspected remote branch set. Its exact relationship to the remote LO06 line must be established locally before integration.

The remote branch `work/lo06-observation-schedule-reconciliation` is the best current integration candidate because it is 112 commits ahead of `feat/project-memory-roadmap` and includes the WBS activity and LO-06 reconciliation work. It is not automatically approved as a release branch.

### 4.2 Local changes in PR8

Reported staged changes:
- `docs/IA_LAB_LOCAL_OBSERVER_STATUS.md`
- `server/app/local_observer.py`
- `server/tests/test_local_observer_security_hardening.py`

Reported untracked paths include preservation folders, S17-E13 backups, client build/dependency artifacts, deploy files, and a test backup. Their contents and intended disposition have not been inspected in this remote audit.

### 4.3 Runtime and resource constraints

The PD-T00 capture reports:
- RAM: 92 GiB total, 59 GiB available.
- RTX A400: 2,445 MiB used of 4,094 MiB; llama.cpp process present.
- RTX 3060: 9,656 MiB used of 12,288 MiB; llama.cpp process present.
- IA-LAB API service active; Publisher service inactive.

This is one point-in-time snapshot, not a capacity benchmark. The scheduler must use fresh per-device telemetry and must not infer available capacity from nominal VRAM alone.

### 4.4 Persistence

The current architecture describes `server/data/project_memory.sqlite3` and `IA_LAB_MEMORY_DB`. Persistent deployment volume and restore behavior have not been demonstrated by this audit. Do not claim durable Project Director continuity until a restore test passes.

## 5. Immediate prioritized gaps

### G0 — Reconcile and protect current work
- Inspect all local worktrees, branch refs, staged diffs, untracked files, and backups.
- Determine exact common ancestry and patch overlap.
- Preserve local-only work.
- Select one integration branch and record source commits.

### G1 — Governance core
- Product lifecycle registry.
- Task contract schema.
- Deterministic state-transition engine.
- Plane A/Plane B enforcement.
- Policy/permission matrix.

### G2 — Evidence and acceptance
- Unified Evidence Ledger.
- Distinct claimed/submitted/verified/accepted/released facts.
- Independent QA and evidence adapters.
- Provenance, redaction, integrity, and freshness validation.

### G3 — Scheduler
- Specialist and agent profile registry.
- Runtime/model capability registry.
- Per-GPU UUID telemetry and measured resource constraints.
- Queue, lease, heartbeat, timeout, cancellation and concurrency policy.

### G4 — Context and recovery
- Deterministic Context Assembly with provenance.
- Bounded retry and idempotency contracts.
- Checkpoint and recovery workflow.
- Replan proposals separate from applying schedule changes.

### G5 — Human Control Cockpit
- Decision queue by impact/risk/urgency/reversibility.
- Delay and decision-cost accounting.
- Pre-authorized low-risk actions.
- Explicit owner approval for protected/high-risk actions.

## 6. Verification still required

Before any phase is marked complete:
1. Run focused Project Director/WBS/schedule/observer/evidence tests on the exact selected commit.
2. Run the full backend suite and frontend checks on that commit.
3. Verify API routes and persistence against a temporary test database.
4. Verify service configuration and persistent database path locally.
5. Perform a backup-and-restore test.
6. Test behavior with both inference runtimes unavailable.
7. Test unauthorized state and protected-core changes.
8. Record exact commit, commands, exit codes, test counts, and artifact hashes.

**Current audit verdict:** the existing Project Director has a meaningful planning/schedule foundation. The next engineering step is not a rewrite. It is to protect and reconcile that foundation, then implement product lifecycle, task contracts, unified evidence/acceptance, scheduler, context assembly, and recovery as incremental, tested capabilities.
