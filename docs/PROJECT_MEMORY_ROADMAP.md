# Historical note — Project Memory

This document describes the initial Project Memory proposal and its persistence foundation.

**The product direction is Project Director.** The authoritative architecture, operating model, MVP sequence, visibility boundaries, and integrity rules are documented in [PROJECT_DIRECTOR_ARCHITECTURE.md](./PROJECT_DIRECTOR_ARCHITECTURE.md).

## Current implementation

- SQLite task registry and idempotent canonical module/task seed.
- Additive migration of existing records with WBS planning fields: objective, work description, expected outcome, acceptance criteria, maturity, owner, priority, planned/actual dates, duration, dependencies, and milestone.
- GET/PUT work-item API with before/after history.
- Append-only activity ingestion endpoint: POST `/api/project-memory/activity-events`.
- Activity events preserve source, actor, session, runtime, model, process PID, GPU UUID, confidence, payload, and timestamp.
- Project Director workspace exposes WBS planning fields, a date-based schedule timeline, and activity ledger.

## API

- GET `/api/project-memory`
- PUT `/api/project-memory/items/{item_id}`
- POST `/api/project-memory/activity-events`

The event endpoint records observations; it does not infer completion or change task state. Producers for external chats, agents, process/GPU telemetry, and filesystem changes still need to be integrated.

## Persistence contract

- Default SQLite database: `server/data/project_memory.sqlite3`.
- Override: `IA_LAB_MEMORY_DB`.
- Startup seeding is idempotent and does not overwrite existing task state.
- `verified` and `accepted` require evidence references; acceptance follows verification.
- Additive schema migrations preserve existing task rows.

## Remaining limitations

- Parent/child WBS beyond the canonical module/section/task tree is not yet first-class.
- No baseline snapshot, calendar-aware scheduling, dependency validation, or critical path.
- No automatic chat/agent/process/GPU/filesystem event producers.
- No automatic evidence verification against GitHub or CI.
- No deviation engine or controlled recovery workflow.
- Durable deployment storage has not been verified.
