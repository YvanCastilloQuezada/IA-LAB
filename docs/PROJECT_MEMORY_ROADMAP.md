# Historical note — Project Memory

This document describes the initial Project Memory proposal implemented as the first persistence layer.

**The product direction has been superseded by Project Director.** The authoritative architecture, operating model, MVP sequence, visibility boundaries, and integrity rules are now documented in [PROJECT_DIRECTOR_ARCHITECTURE.md](./PROJECT_DIRECTOR_ARCHITECTURE.md).

The existing `/api/project-memory` routes and SQLite tables remain as a compatibility foundation during the transition. They currently persist the canonical module/task registry, execution status, notes, next action, evidence references, decisions, and before/after event history.

Do not interpret the legacy API name as the product scope. Project Director must evolve this foundation into a WBS, schedule, activity ledger, agent/resource attribution, evidence verification, and controlled intervention system.

## Existing persistence contract

- Default SQLite database: `server/data/project_memory.sqlite3`.
- Override: `IA_LAB_MEMORY_DB`.
- Startup seeding is idempotent and does not overwrite existing task state.
- GET `/api/project-memory` returns modules, task records, and recent events.
- PUT `/api/project-memory/items/{item_id}` updates one task and appends a before/after event.
- `verified` and `accepted` require evidence references; acceptance follows verification.

## Known limitations retained for the transition

- Initial task statuses are seeded as planned and must be reconciled against actual repository evidence.
- Evidence references are operator-entered and are not independently validated yet.
- WBS parent-child relations, maturity, owners, dates, durations, dependencies, priorities, and milestones are not first-class persisted fields yet.
- No live chat/tool/process/file event ingestion exists yet.
- No Gantt/critical-path engine or safe recovery workflow exists yet.
- Durable deployment storage has not been verified.
