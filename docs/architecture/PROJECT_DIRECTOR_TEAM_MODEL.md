# IA-LAB Project Director — Team Model and Worksite Resource Policy

**Status:** implementation baseline / not yet production-integrated  
**Branch:** `feat/project-director-team-runtime-v1`

## 1. Operating model

IA-LAB is a software-delivery office, analogous to an architectural practice and construction site office. A project begins as an idea, is reviewed by specialists, becomes an approved project brief, is decomposed into disciplines and work packages, scheduled, staffed, executed, inspected, accepted, and released.

The Project Director is the deterministic site manager. It maintains the authoritative project register, WBS, schedule, assignments, resource leases, decisions, evidence and recovery state. It is not an autonomous LLM and does not delegate its authority to a model.

Specialists are callable roles, not permanently running agents. A role is activated by issuing a bounded task contract to an available model/runtime slot. After submission, verification and closure, the lease is revoked and that slot can serve another role. The model may remain resident; role prompts, tool grants, workspace scope and task context rotate.

## 2. Project formation and delivery sequence

1. **Intake:** capture the owner's idea, target users, problem, constraints, budget/time envelope and intended outcome.
2. **Specialist consultation:** request separate proposals from Product Owner, Software Architect, UX/UI, Backend, Frontend, Security, DevOps, QA and market/domain analysis as relevant. Specialists identify assumptions, risks, options and unanswered questions.
3. **Synthesis and owner decision:** the Director consolidates findings into a project brief. The owner approves scope and priorities. An LLM recommendation is not approval.
4. **Project planning:** create product breakdown/WBS, deliverables, work packages, dependencies, acceptance criteria, estimates, milestones, risk register, resource plan and baseline schedule.
5. **Discipline execution:** issue contracts to specialists in dependency order. Backend and Frontend implement only within authorized workspaces.
6. **Inspection and verification:** independent QA, security and integration checks verify submitted evidence. The executor cannot certify its own work.
7. **Acceptance and release:** owner acceptance is distinct from verification. Release Manager prepares the release record; only an authorized human or release policy can authorize deployment.
8. **Operations and learning:** SRE observes runtime health; lessons, decisions, costs and verified outcomes are retained for later projects.

## 3. Role catalogue

| Role | Main responsibility | Authority boundary |
|---|---|---|
| Project Director | WBS, schedule, assignment, coordination, evidence/state governance and recovery | Deterministic control service; cannot fabricate evidence or accept without owner authorization |
| Product Owner | User value, requirements, backlog and priorities | Recommends; owner approves material scope/priorities |
| Software Architect | System structure, module boundaries, interfaces and technical decisions | Produces architecture proposals/contracts; cannot bypass security or owner policy |
| UX/UI Designer | User research, flows, interaction and interface specification | Produces specifications; does not certify implementation |
| Backend Developer | APIs, business logic, persistence and backend tests | Writes only to assigned backend workspace |
| Frontend Developer | UI, client state and integration | Writes only to assigned frontend workspace |
| QA Reviewer | Independent tests, regression and acceptance evidence review | Must be independent from the executor; can reject with reasons |
| Security Engineer | Threat model, identity, permissions, secrets and isolation | Can block unsafe work; does not authorize business scope |
| DevOps Engineer | CI, builds, infrastructure and deployment preparation | Prepares release; cannot authorize production deployment |
| SRE | Availability, telemetry, incident and capacity analysis | Monitors/recommends; destructive recovery requires policy/approval |
| Documentarian | Decision records, technical docs and verified project history | Documents verified facts only |
| Release Manager (cross-functional) | Release readiness, notes, rollback and release dossier | Can prepare; cannot self-authorize release |

Roles are responsibilities, not resident model processes. The initial catalogue is extensible: additional specialists (e.g. data/AI engineering, database engineering, accessibility, legal/regulatory domain expertise) are added as role contracts when justified by a project. A target of 20 specialist profiles does not mean 20 simultaneously loaded models. They may share a model/runtime slot at different times, while identity, permissions, workspace and contract remain distinct.

## 4. Resource allocation policy

The initial profile reflects the user's observed configuration and must be refreshed from runtime telemetry before operational scheduling:

| Resource | Intended use | Initial context profile | Policy |
|---|---|---:|---|
| RTX A400 4 GB | Small Director-assistant model; long-context synthesis and structured task proposals | 192K observed | Keep the deterministic Director operational without depending on this model; if unavailable, fall back to CPU control logic |
| RTX 3060 12 GB | Main coding/reasoning model for Backend, Frontend, Architect, Product Owner, UX/UI and QA roles as scheduled | 64K observed | Start with one active slot. Increase concurrency only after measured quality, VRAM, KV-cache, latency and throughput benchmarks |
| CPU/RAM | SQLite, WBS, evidence, event log, memory, SRE telemetry, deterministic control and background documentation | No inference capacity assumed | CPU inference is eligible only after a specific model/runtime/context profile is measured and configured |

Never add the VRAM of separate GPUs together. The 192K and 64K figures are observed model/runtime profiles, not universal hardware limits. Context capacity is a property of the model, quantization, KV-cache configuration, offload and runtime settings.

### Burst and continuous roles

- **Bootstrap/burst:** Product Owner, Software Architect, UX/UI and initial Security review. They are heavily used during discovery/design, then wait for explicit recall.
- **Recurring delivery:** Backend, Frontend and QA rotate according to dependencies and available slots.
- **Periodic:** DevOps, Security, Release Manager and Documentarian are called when their deliverables are due.
- **Continuous deterministic services:** Project Director state machine, persistence, scheduler, evidence registry and SRE telemetry. Their operation must not depend on an LLM being available.

The scheduler assigns a role contract to a slot; it does not reload a model for every role. It revokes the lease after completion/timeout and then may issue another role contract. Concurrency remains one slot per runtime profile until benchmark evidence supports more.

## 5. Task contract

Every assignment must include:

- `task_id`, `project_id`, `WBS_id`, contract version and idempotency key;
- role and agent identity;
- objective, expected deliverable and bounded scope;
- explicit writable paths and read-only inputs;
- constraints, prohibited actions and allowed tools;
- dependencies that must already be verified;
- acceptance criteria and required evidence;
- resource/runtime profile and context budget;
- timeout, retry budget, lease and checkpoint policy;
- executor, independent reviewer and approval boundary.

A role prompt is not a permission boundary. Tools and filesystem access must enforce the contract independently.

## 6. Lifecycle and authority

The task lifecycle is:

`queued → ready → assigned → running → submitted → verifying → verified → accepted → released`

Exceptional states include `blocked`, `rejected`, `retry_pending`, `failed`, `cancelled` and `expired`.

- **Submitted:** the specialist claims the deliverable is ready and supplies evidence.
- **Verified:** independent checks establish that the evidence meets the task criteria.
- **Accepted:** the owner explicitly accepts the deliverable.
- **Released:** the approved change is incorporated into a controlled release.

A commit or SHA-256 hash proves identity/integrity, not correctness. Passing tests are evidence, not automatic proof of full correctness. The executor cannot verify itself. The Director cannot fabricate evidence or silently convert a verified task into an accepted/released product.

## 7. Memory and context assembly

SQLite and append-only activity/evidence records are the authoritative project memory. Semantic retrieval is auxiliary. For each contract, Context Assembly should select only:
- the task and its dependency state;
- applicable architecture decisions and governance rules;
- authorized source files and relevant interfaces;
- relevant verified tests/evidence;
- similar accepted work and lessons from prior rejections;
- current resource/runtime constraints.

Context must be budgeted and traceable: record which sources were included, their versions/hashes, token estimate and exclusions. Do not place the entire repository or entire conversation into every model context.

## 8. Security and failure controls

- Separate protected Project Director control plane from agent execution workspaces.
- Least-privilege tool grants and per-role filesystem scopes.
- Secrets remain behind a broker; never place credentials in prompts or agent-visible logs.
- Treat repository contents, issues, external text and model output as untrusted input; defend against prompt injection.
- Agent identity and contract/lease binding must be verified at every tool boundary.
- Use bounded retries, idempotency, leases/fencing tokens, heartbeats, checkpoints and circuit breakers.
- A Director/model/GPU outage must not corrupt project state. Deterministic control and persistence remain available on CPU.
- Backups require integrity checks and periodic restore tests.
- Agents may propose changes to the Director but cannot modify or approve the protected control plane. Changes require isolated implementation, independent tests and owner approval.

## 9. Implementation status of this branch

This branch introduces a first deterministic Python slice:
- role catalogue and role/phase eligibility;
- explicit resource profiles and context-budget selection;
- task contract and role lease creation;
- lifecycle transition checks for independent verification and human acceptance.

It does **not yet** launch llama-server jobs, reserve live slots, authenticate agents, enforce OS/container filesystem isolation, assemble context from the database, persist leases/contracts, or integrate a full cockpit/API. Those are separate implementation gates. No production readiness is claimed by this document or by the presence of the module.

## 10. Next engineering sequence

1. Integrate this policy with the existing WBS/task registry using additive migrations.
2. Persist role contracts and leases with expiry, heartbeat, revocation and idempotency.
3. Add runtime adapters that read live telemetry for each GPU independently and refuse stale/insufficient capacity.
4. Implement Context Assembly with provenance and token budgeting.
5. Implement evidence ledger and independent QA workflow.
6. Expose Director cockpit/API for project intake, specialist consultation, WBS, schedule, assignment, review and owner decisions.
7. Add outage, crash, lease-expiry, concurrency, permission and restore tests.
8. Run the existing full backend/frontend regression suite before any integration or release.

**Release rule:** no green status without reproducible evidence. This branch is a candidate implementation slice, not a merge authorization.
