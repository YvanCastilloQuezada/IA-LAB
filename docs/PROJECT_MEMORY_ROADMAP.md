# IA-LAB — Project Memory & Roadmap

## Purpose

Project Memory is the structured continuity register for IA-LAB. It preserves the canonical project tree, task states, decisions, evidence references, and next actions independently of chat history or the active language model.

It is distinct from Memory Lab's semantic/RAG retrieval. RAG can retrieve documents; it is not the authority for project state.

## Navigation

The cockpit exposes **Project Memory** as a cross-cutting top-level module, not as an eighth GPU & Runtime submenu. Its six sections are:

1. Project Structure — canonical modules, submodules, and tasks.
2. Roadmap & Tasks — task status, progress notes, and next action.
3. Decisions — current decision attached to each task and its change history.
4. Evidence — references to tests, commits, pull requests, reports, and artifacts.
5. Continuity — pending next actions for resuming work.
6. Memory Integrity — storage location and recent event history.

All top-level modules and submodules have a short description available in the navigation tooltip and in the contextual description panel at the top of the cockpit.

## Persistence contract

The API uses SQLite through server/app/project_memory.py.

- Default database: server/data/project_memory.sqlite3 (resolved relative to the server package).
- Override with IA_LAB_MEMORY_DB to place the database on a durable mounted volume.
- The API creates the schema and seeds missing canonical task rows idempotently. Existing task state is not overwritten on startup.
- Every task update writes the current state and appends a before/after event to project_events.
- GET /api/project-memory returns the canonical tree, task records, and recent events.
- PUT /api/project-memory/items/{item_id} updates one task.

**Deployment requirement:** a SQLite file in an ephemeral container filesystem is not durable across replacement of that container. Production deployment must mount persistent storage and set IA_LAB_MEMORY_DB to a path on that volume. Backups of the SQLite database are required for disaster recovery.

## Task status vocabulary

- not_started
- planned
- in_progress
- blocked
- implemented
- verified
- accepted
- discarded

Implemented, verified, and accepted are separate states. A verified task should have at least one evidence reference. The UI warns when verified is selected without evidence; server-side policy enforcement is a future hardening task.

## Current limitations

- The initial task registry is seeded as planned. It is a baseline to audit, not a claim that every listed task is untouched. Existing work must be reconciled against repository evidence before changing task states.
- Evidence is stored as references supplied by the operator; the current API does not independently validate GitHub URLs, commit SHAs, test logs, or file hashes.
- Dependencies and priorities are not yet first-class persisted fields.
- The current event log records before/after snapshots; it does not yet provide a dedicated restore/rollback API.
- The app cannot guarantee durable storage until the deployment volume is configured and tested.

## Initial acceptance checklist

- [ ] Backend tests for seed idempotency, update persistence, validation, and event history.
- [ ] Frontend build and tests.
- [ ] Configure persistent volume in the actual deployment environment.
- [ ] Restart the API and verify task state survives.
- [ ] Reconcile initial task states using commits, tests, and existing artifacts.
- [ ] Add dependency/priority fields and explicit evidence verification policy.
