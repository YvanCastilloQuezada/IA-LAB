# IA-LAB Governance Constitution

**Status:** Proposed for review  
**Scope:** IA-LAB platform and its Project Director control plane  
**Canonical repository:** YvanCastilloQuezada/IA-LAB

## 1. Constitutional principle

> Los modelos razonan. Los especialistas ejecutan. Los motores deterministas gobiernan. El sistema de evidencias demuestra. El Project Director coordina y controla. El propietario conserva la autoridad final.

This constitution governs how IA-LAB plans, delegates, observes, verifies, accepts, and releases work.

## 2. Project Director is a control system, not an autonomous model

Project Director (PD) is the deterministic project-governance and direction layer. Language models may analyze, recommend, plan, explain, and generate candidate changes. They do not become the source of truth for project state, authorization, evidence validity, resource availability, acceptance, or release.

The authoritative project registry, explicit policies, validated state transitions, and recorded evidence determine system state.

## 3. Protected governance plane and execution plane

### Plane A — Protected governance

Plane A contains:
- Project Director core and state-transition rules.
- Product and project registries.
- Task contracts and WBS authority.
- Authorization and policy enforcement.
- Decision records.
- Evidence integrity and acceptance rules.
- Recovery authorization and audit history.

Execution agents must not directly modify Plane A policies, permissions, or state-machine rules. Proposed changes to Plane A require isolated implementation, independent verification, and explicit owner approval.

### Plane B — Construction and execution

Plane B contains product workspaces, worktrees, specialist executions, model/runtime integrations, tests, build tools, and other IA-LAB product modules.

Plane B may produce proposals and evidence for Plane A. It cannot grant itself additional authority or approve its own results.

## 4. Deterministic authority and model boundaries

The Project Director control plane must continue to preserve and enforce project state when all inference runtimes and GPUs are unavailable. CPU/RAM-hosted deterministic services own governance, persistence, scheduling policy, and evidence indexing. Models are optional reasoning workers.

No GPU is a governance dependency. GPU resources are independent physical devices identified by stable hardware identity (UUID where available); their VRAM is never summed as if devices formed one memory pool.

## 5. Work, evidence, acceptance, and release are distinct

The following are separate facts and must not be collapsed into one status:
1. **Claimed:** an agent or person reports completion.
2. **Submitted:** an identifiable artifact or result has been delivered.
3. **Verified:** required checks ran and their evidence passed defined criteria.
4. **Accepted:** the authorized owner or policy accepted the deliverable.
5. **Released:** an authorized release action made the accepted result available.

A model's statement, a process exit code, a commit, or a passing subset of tests does not independently establish acceptance or release.

## 6. Product lifecycle is not task lifecycle

A product has its own lifecycle state, independently from the state of its WBS work items. The Project Director must consult the product state before scheduling work. For example, a product in maintenance must not silently continue receiving construction work; such work must be explicitly classified and authorized.

## 7. Evidence and integrity

- No evidence, no verified state.
- Hashes establish artifact identity/integrity, not software correctness.
- Correctness requires applicable tests, inspection, and acceptance criteria.
- Observations, reports, inferences, and verified facts must retain distinct provenance.
- Evidence must preserve source, timestamp, artifact identity, relevant versions, and validation outcome.
- Redaction must occur before evidence is persisted or exposed where sensitive data may be present.
- Incomplete or unavailable evidence must remain explicitly unknown or partial; it must not be converted into a pass.

## 8. Human authority and decision cost

Human approval is risk-based, not required for every trivial operation. Pre-authorized, reversible, low-risk actions may proceed within explicit policy limits.

Explicit owner approval is required for, at minimum:
- Changes to Plane A governance, permissions, or security policy.
- Destructive or difficult-to-reverse operations.
- Scope changes and material replanning.
- Production data migrations and deployments.
- Acceptance or release where the applicable policy reserves authority to the owner.

Decision requests should state impact, risk, urgency, reversibility, consequences of delay, and estimated human/compute decision cost. Similar low-impact decisions may be grouped only when the governing policy permits it.

## 9. Resource governance

- Measure resource availability before assignment.
- Keep GPU scheduling per physical device.
- Start with one inference slot per model/runtime configuration until representative benchmarks justify concurrency.
- Record effective context, latency, throughput, VRAM, RAM, errors, and relevant runtime configuration.
- Do not infer power/energy cost without a reliable measurement source.
- The Project Director must remain operational if GPU inference is unavailable.

## 10. Safe recovery and change control

- Preserve original work and evidence before recovery.
- No automatic destructive reset, force push, deletion, or overwrite.
- Retries must be bounded, observable, and informed by prior failure evidence.
- Recovery operations must be idempotent or protected against duplicate effects.
- Replanning and schedule changes are distinct from recommendation approval.
- A schedule analysis approval does not itself apply dates or mutate a baseline.

## 11. Persistence and continuity

The initial implementation may use SQLite with additive, versioned migrations, transactional writes, append-only event records, and snapshots. Durable deployment requires persistent storage and a verified restore procedure. A successful database write or backup copy is not proof of recoverability until restoration is tested.

## 12. Product separation

SREO (Software Reverse Engineering & Optimization) is a separate IA-LAB product/module with its own lifecycle and execution contracts. Project Director governs and supervises SREO through explicit interfaces; SREO is not part of the Project Director core.

## 13. Definition of green

A capability is green only when:
- Its implementation exists and is integrated.
- Its contract and operational boundaries are documented.
- Relevant tests pass.
- Failure and safety cases are tested proportionally to risk.
- Evidence identifies the exact code and test result.
- Known limitations are disclosed.

**No Evidence = No Green.**

## 14. Amendment policy

This constitution is version-controlled. Changes to governance rules require a documented rationale, impact analysis, independent verification, and explicit owner approval. An execution agent or model cannot unilaterally amend or approve this constitution.
