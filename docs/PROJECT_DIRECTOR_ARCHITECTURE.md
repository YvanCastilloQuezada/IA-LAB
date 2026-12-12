# IA-LAB — Project Director

## Purpose and authority

Project Director is the operational direction and control layer for IA-LAB. It combines the canonical project plan (WBS), schedule, execution progress, resource assignment, live activity observation, evidence, decisions, and durable continuity.

It is not merely a chat memory or a task list. It must let the project owner compare:

1. What the approved plan says should happen.
2. What an agent or human reports doing.
3. What the instrumented environment actually observes.
4. What evidence demonstrates the result.

The structured project registry is authoritative for scope and accepted state. Semantic/RAG memory is a retrieval aid and must never override the registry.

## Navigation model

Project Director is a cross-cutting top-level cockpit module. Its sections are:

1. **Direction Center** — project situation, active fronts, blockers, and decisions requiring intervention.
2. **WBS / Structure** — project, modules, submodules, activities, subactivities, deliverables, and acceptance criteria.
3. **Activities & Progress** — execution state, progress, responsible party, priority, and next action.
4. **Schedule / Gantt** — planned and actual dates, durations, dependencies, milestones, baseline, and critical path.
5. **Live Activity** — instrumented conversations, agent sessions, tool actions, commands, and uncommitted local file changes.
6. **Agents & GPUs** — attribution chain from activity to agent, session, model/runtime, process, and physical GPU UUID.
7. **Decisions** — approved decisions, rationale, alternatives, and decision history.
8. **Evidence** — local diffs, tests, commits, pull requests, CI results, reports, and acceptance records.
9. **Continuity & Integrity** — last valid work point, recovery points, event history, persistence, and consistency.

The cockpit navigation and the workspace tabs use the same functional vocabulary. The old Project Memory name is retained only for historical API/table compatibility; the product-facing capability is Project Director.

## Operational model

### Work hierarchy

The canonical hierarchy is:

`Project → Phase → Module → Submodule → Activity → Subactivity → Deliverable`

Every schedulable work item should eventually carry:
- Stable identifier and parent identifier.
- Objective and scope.
- Work description and expected outcome.
- Acceptance criteria.
- Execution status and maturity level as separate dimensions.
- Responsible human, agent, or team.
- Planned start, planned finish, duration, and actual dates.
- Dependencies, priority, milestone/deliverable markers.
- Progress notes, next action, evidence references, and event history.

### Execution status

- `not_started`
- `planned`
- `in_progress`
- `blocked`
- `implemented`
- `verified`
- `accepted`
- `discarded`

### Maturity

Maturity is independent of execution status:
- `initial`
- `basic`
- `intermediate`
- `advanced`
- `strengthened`
- `integrated`
- `consolidated`

An activity can be accepted at the current delivery level (for example, MVP/basic) while its maturity remains basic. This permits a complete first product to advance across all modules before deepening each one.

## Live observation and GPU attribution

A GPU is a physical resource, not an agent identity. One GPU may host multiple processes; one agent may change runtime or GPU. The system must not assume a one-to-one relationship.

The target attribution chain is:

`Project → WBS item → agent → session → model/runtime → process → GPU UUID → observed changes → evidence`

Observation sources, when explicitly instrumented:
- Chat/session messages, instructions, and decisions.
- Agent identity, session identity, declared objective, and tool calls.
- Runtime/model identity and process ancestry.
- GPU telemetry and process-to-GPU correlation.
- Command execution metadata and sanitized results.
- File creation, modification, deletion, and local diffs before commits.
- Git branch, commits, pull requests, and CI.

**Visibility boundary:** Project Director can only observe conversations and actions delivered by integrated/instrumented interfaces. It cannot silently read arbitrary external chat applications. The UI must disclose unavailable sources and must never invent live activity.

### Observation versus evidence

- An agent message is a report, not proof of execution.
- A process on a GPU proves resource use, not task completion.
- A local diff proves that files changed, not that the change is correct.
- A commit proves a repository snapshot exists, not that the task is complete.
- Passing tests provide scoped evidence, not automatic acceptance of the whole deliverable.

The Director may update observed facts automatically and propose task-state changes. Verification and acceptance must satisfy explicit criteria. Scope changes, replanning, reassignment, and destructive recovery actions require owner authorization.

## Deviation and recovery policy

When observed work diverges from the assigned WBS item, the Director should:
1. Record the discrepancy and its evidence.
2. Explain the difference between planned and observed work.
3. Recommend continue, pause, return to scope, or request replanning.
4. Preserve the current worktree and create a recoverable checkpoint before any rollback.
5. Identify useful versus out-of-scope changes.
6. Request authorization before destructive actions or branch resets.

No automatic `git reset --hard`, force push, or deletion is permitted merely because an agent appears off-task.

## MVP delivery strategy

The MVP is integrated breadth-first: every top-level IA-LAB module gets a usable project structure and a basic management record; then the system is strengthened module by module. This is not a set of empty mock screens. Each MVP capability must persist data and expose its real implementation status.

### MVP-0 — Project registry and continuity (current foundation)
- Canonical module/submodule/task tree.
- SQLite persistence and idempotent seed.
- Execution status, notes, next action, decision, evidence references.
- Before/after event history.
- Product-facing Project Director navigation and initial workspace sections.

### MVP-1 — WBS and planning data
- Stable parent/child work-item hierarchy.
- Objective, work description, expected result, acceptance criteria.
- Execution status plus independent maturity.
- Responsible human/agent/team.
- Priority, planned dates, duration, actual dates, dependencies, milestones.
- Additive database migrations that preserve existing records.

### MVP-2 — Operational activity ledger
- Append-only event ingestion contract.
- Agent/session/runtime/process/GPU identity fields.
- Capture instrumented chat decisions and tool activity.
- File change and local diff events before commit.
- Explicit source, timestamp, confidence, and correlation identifiers.

### MVP-3 — Direction dashboard and schedule
- WBS tree and editable work-item details.
- Gantt view from persisted dates and dependencies.
- Planned versus actual progress and milestones.
- Live activity stream with source freshness and unavailable-source indicators.
- GPU/process/resource panel linked to WBS work.

### MVP-4 — Evidence, deviation, and safe intervention
- Evidence adapters for GitHub, CI, tests, and local changes.
- Rule-based deviation detection.
- Director recommendations and owner approvals.
- Recovery checkpoints and non-destructive rollback proposals.
- Audit trail for every intervention.

## Current implementation truth

Implemented in the current branch:
- SQLite-backed project task registry.
- Idempotent canonical module/task seeding.
- GET and PUT API for project memory records.
- Execution status validation; verified/accepted require evidence references; accepted follows verified.
- Before/after event history.
- Project Director product navigation and initial sections for WBS, schedule, activity, resources, decisions, evidence, and continuity.

Not implemented yet:
- First-class WBS parent/child entities and scheduling fields.
- Maturity dimension.
- Full Gantt baseline management and planned-versus-actual variance analytics.
- Responsible-agent assignment and agent/session registry.
- Chat/tool/process/file event ingestion.
- Persistent live activity and GPU-to-agent attribution.
- GitHub/CI evidence verification adapters.
- Deviation engine and authorized recovery workflow.
- Verified durable deployment volume.

The Schedule, Live Activity, and Agents & GPUs views currently disclose these gaps. They are not represented as connected or live.

## Persistence contract

The existing API uses SQLite through `server/app/project_memory.py`.

- Default database: `server/data/project_memory.sqlite3`.
- Override: `IA_LAB_MEMORY_DB`.
- Existing task records are not overwritten during startup seeding.
- Task updates append before/after records to `project_events`.
- GET `/api/project-memory` returns modules, task records, state-change history, and recent activity events.
- PUT `/api/project-memory/items/{item_id}` updates one work item and its planning fields.
- POST `/api/project-memory/activity-events` appends one observed event; it does not automatically change task status.
- GET `/api/project-memory/items/{item_id}/activity` returns a read-only, descending-ID page of observed events explicitly linked to one WBS item. `limit` is bounded to 1–200 and `before_id` provides stable cursor pagination. Events without `work_item_id` are not attributed to a task. Reading this feed never changes execution status, maturity, evidence, or acceptance.

A SQLite file inside an ephemeral container is not durable across container replacement. Production deployment must mount persistent storage, configure `IA_LAB_MEMORY_DB` to that volume, and verify survival after restart. This has not been confirmed by repository CI.

## Integrity rules

- No evidence, no verified/accepted state.
- Observed activity is not task completion.
- A commit is not acceptance.
- GPU identity is by physical UUID, not CUDA index.
- VRAM across different GPUs is never summed as if it were one device.
- No inferred live state when a source is unavailable.
- No destructive recovery without checkpoint and explicit authorization.
- Project registry is authoritative; RAG is not the source of truth.

## Schedule calculation contract

The API exposes `GET /api/project-memory/schedule` and calculates a dependency-based Critical Path Method (CPM) network from active work items.

- Time unit: **inclusive calendar days**. No business-day calendar, holidays, or working-week assumptions are inferred.
- A task duration uses its explicit `duration_days` when present; otherwise it is derived from a valid `planned_start` and `planned_finish` as `(finish - start) + 1`.
- Discarded tasks are excluded from the active network.
- Every other active task must have a usable duration and valid active dependencies before a global project duration or critical path is reported.
- If any active task lacks a duration or has an invalid dependency, the endpoint returns `complete=false`, lists the missing inputs, and returns no partial critical path. This avoids presenting a misleading project-wide result.
- When complete, the endpoint returns early/late start and finish offsets, total float, all zero-float critical activities, one deterministic connected representative critical sequence, and project duration. Parallel critical sequences are not flattened into one fictitious path.
- Offsets are relative network-day indices, not calendar dates. They do not establish a baseline date.
- This calculation is not yet baseline management, resource leveling, working-day scheduling, or planned-versus-actual variance analysis.


## Schedule baselines and variance

The API provides immutable schedule snapshots through `POST /api/project-memory/schedule/baselines`, lists them through `GET /api/project-memory/schedule/baselines`, and compares current actual dates through `GET /api/project-memory/schedule/baselines/{baseline_id}/variance`.

- A baseline covers active work items that have both planned start and planned finish dates at the moment of approval.
- Active items without both planned dates are recorded as explicitly excluded from that baseline; they are not silently treated as new work in later variance reports.
- The scoped baseline must have a valid dependency graph and a complete CPM calculation. A dependency on an excluded or unknown task blocks the baseline.
- Explicit duration must agree with the inclusive calendar-day span of the planned dates. This prevents a frozen snapshot from storing contradictory duration and date data.
- The baseline snapshot stores task identity, planned dates, duration, dependencies, milestone flag, owner, project duration, and critical-path data. Its canonical JSON is sealed with SHA-256; variance reads verify the digest and return HTTP 409 if the stored snapshot was altered. Existing snapshots are never updated by ordinary task edits.
- Variance compares actual start/finish dates to the frozen planned dates. A task not started after its planned start is marked delayed; started work is marked in progress; actual finish dates produce finish variance in days.
- New tasks added after the baseline are identified separately. Tasks that were present but excluded at baseline remain excluded from the comparison.
- No percentage completion, forecast finish date, or earned-value metric is invented. Missing actual dates remain missing.
- Baseline creation is an explicit owner action. There is no automatic baseline creation, overwrite, or deletion in the current UI.

## Intelligent direction and controlled replanning

The schedule direction increment adds a recommendation-only analysis over a verified immutable baseline.

- `POST /api/project-memory/schedule/baselines/{baseline_id}/proposals` creates an immutable analysis snapshot.
- `GET /api/project-memory/schedule/proposals` lists proposals; `GET /api/project-memory/schedule/proposals/{proposal_id}` verifies and returns one snapshot.
- `POST /api/project-memory/schedule/proposals/{proposal_id}/decision` records one explicit `approved` or `rejected` decision. A decision is append-only and one-shot; reconsideration requires a new proposal.
- Proposal snapshots and baseline snapshots are independently sealed with SHA-256. Read operations reject digest mismatches.
- Delay triggers are limited to schedule facts: planned start/finish dates elapsed without corresponding actual dates, or work started but not finished after its baseline finish.
- The analysis follows baseline dependencies to identify downstream impact and marks activities that were critical in the frozen baseline.
- A downstream activity is not described as delayed merely because it is downstream; its state is explicitly `downstream_dependency_impact`.
- Missing operational causes remain unknown. The system does not infer staffing, productivity, technical difficulty, or other unobserved causes.
- Candidate dates remain unavailable until validated remaining durations, resource availability, working calendar, and recovery constraints are supplied. No forecast date is fabricated.
- Approval means acceptance of the analysis only. It does not apply dates, alter dependencies, change the current schedule, or replace the baseline. Schedule application is a separate future workflow requiring explicit authorization.

This increment does not yet perform resource leveling, working-day calculations, probabilistic forecasting, or automatic schedule mutation.
