# LO-04 — Durable Observation Inbox Contract

Status: Proposed architecture contract
Scope: IA-LAB agent observation ingestion
Branch: work/lo03-correlation-contract

## 1. Problem statement

LO-03 currently supports non-destructive polling and acknowledges an observation only after the LO-02 Event Outbox reports `queued` or `duplicate`. This protects observations while they remain available from a connector, but it does not make an in-memory connector queue durable.

The current `GenericAgentConnector` stores pending observations in a Python list. A process restart before successful enqueue can therefore lose observations that have not reached `SQLiteEventOutbox`.

The LO-02 Event Outbox is durable only after normalized events have crossed the bridge and been enqueued. It is not an ingress journal for raw connector observations.

## 2. Design decision

Introduce a separate, optional **Observation Inbox** persistence contract for connectors or ingestion adapters that need crash-recoverable buffering.

Do not make SQLite a mandatory dependency of the `AgentConnector` base interface. Do not silently change `GenericAgentConnector` into a production connector. Existing explicit-input and in-memory adapters remain useful for tests and controlled injection.

The data flow becomes:

`External Source / Adapter → Observation Inbox → LO-03 Lifecycle → Normalizer → LO-03 Bridge → LO-02 Event Outbox → (separately controlled) Publisher`

The Inbox and Event Outbox have different responsibilities and must remain separate stores.

## 3. Responsibility boundaries

### Observation Inbox

- Durably records accepted raw observations before reporting successful ingestion.
- Enforces uniqueness on the pair `(connector_id, observation_id)`.
- Returns the existing record for an identical replay.
- Rejects reuse of the same identity with different canonical content as an identity conflict.
- Exposes pending observations non-destructively.
- Retains a record until Lifecycle confirms that the Event Outbox has accepted it as `queued` or `duplicate`.
- Records acknowledgement state for recovery and audit.
- Never performs HTTP delivery or calls Publisher.

### Connector

- Obtains observations from its source and supplies source identity/provenance.
- Must not claim durable acceptance unless its configured ingress path has committed the observation to durable storage.
- May use an in-memory queue only when its non-durable semantics are explicitly declared.
- Must not infer actor, session, runtime, model, PID, GPU, WBS, repository, branch, or Git identity when unavailable.

### Lifecycle

- Reads pending observations without destructive collection.
- Normalizes and sends each observation through the existing bridge.
- Acknowledges only after a durable Outbox receipt of `queued` or `duplicate`.
- Leaves observations pending on normalization errors, persistence exceptions, conflicts, unexpected receipt states, or acknowledgement errors.
- Must remain safe under retries and duplicate delivery.

### Event Outbox

- Remains the durable queue for normalized Activity Ledger V2 events.
- Owns outbound delivery state and Publisher retry semantics.
- Is not reused as a raw-observation inbox.

## 4. Proposed storage model

Initial SQLite implementation should use a dedicated database path, independently configurable from both `IA_LAB_MEMORY_DB` and `IA_LAB_OUTBOX_DB`.

Implemented SQLite layout (the initial implementation keeps identity conflicts in a separate diagnostic table rather than as a state on the original observation):

```sql
CREATE TABLE observation_inbox (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    connector_id TEXT NOT NULL,
    observation_id TEXT NOT NULL,
    observation_json TEXT NOT NULL,
    canonical_sha256 TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pending', 'acknowledged')),
    created_at TEXT NOT NULL,
    acknowledged_at TEXT,
    UNIQUE(connector_id, observation_id)
);
CREATE INDEX idx_observation_inbox_pending
    ON observation_inbox(connector_id, status, id);

CREATE TABLE observation_inbox_conflicts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    connector_id TEXT NOT NULL,
    observation_id TEXT NOT NULL,
    existing_sha256 TEXT NOT NULL,
    attempted_sha256 TEXT NOT NULL,
    detected_at TEXT NOT NULL
);
```

`quarantined` is not implemented in this increment. It requires an explicit audited operator workflow and must not be implied by the current schema.

The implementation must use canonical JSON with deterministic key ordering, compact separators, UTF-8, and rejection of NaN/infinity. Validate the serialized size before insertion. Do not store credentials, secrets, full source files, or unbounded tool output in observation payloads.

A content digest establishes consistency of stored bytes; it does not authenticate the source or prove that an event actually occurred.


## 5. Atomic admission limits

The application initializes this Inbox during API startup through `SQLiteObservationInbox.from_environment()` and exposes the instance as `app.state.observation_inbox`. This makes configuration available to explicitly wired ingestion adapters; it does not discover or register any external connector.

Supported environment variables:

- `IA_LAB_OBSERVATION_INBOX_DB`: dedicated SQLite path (existing default applies when unset).
- `IA_LAB_OBSERVATION_INBOX_BUSY_TIMEOUT_MS`: bounded busy timeout in milliseconds (default 10000; valid range 1–30000).
- `IA_LAB_OBSERVATION_INBOX_MAX_PENDING_GLOBAL`: optional positive integer global pending limit.
- `IA_LAB_OBSERVATION_INBOX_MAX_PENDING_PER_CONNECTOR`: optional positive integer per-connector pending limit.

Unset or blank capacity variables preserve unlimited behavior. Invalid nonblank values fail startup; they are never silently interpreted as disabled limits. Every process writing to the same Inbox must use identical capacity settings. The Inbox still does not register an agent source or imply automatic observation capture.

The read-only endpoint `GET /api/observations/inbox/status` reports configured limits, queue counts, storage telemetry, and global capacity assessment when a global limit is configured. It deliberately omits the database path and reports `automatic_capture: false`; it is an operational diagnostic, not an ingestion or Publisher control.

The SQLite Inbox accepts optional constructor limits `max_pending_global` and `max_pending_per_connector`. Both default to `None`, preserving the previous unlimited behavior unless an operator explicitly configures a positive integer.

For a new observation identity, `put()` checks configured pending counts after acquiring `BEGIN IMMEDIATE` and before inserting. Because the count and insert occur under the same SQLite write transaction, concurrent producers sharing the database cannot both consume the final available slot. When a limit is reached, the operation raises `InboxCapacityExceeded` and rolls back without creating an observation row.

Identity handling precedes admission checks: an identical retry remains a duplicate, and changed content for an existing identity remains a recorded conflict even when the pending queue is at capacity. Acknowledgement releases pending capacity but does not delete the acknowledged record. Limits are process configuration, not persisted database settings; all processes writing to one Inbox must therefore use a consistent configuration.

The configured limits apply to pending observation rows. Conflict diagnostics and acknowledged history are not included in the pending count and are not automatically deleted. This mechanism is count-based backpressure, not a disk-byte quota; maximum record sizes remain separately enforced.


## 6. Read-only capacity assessment

The implementation provides `check_capacity(max_pending, connector_id=None)` as a read-only assessment of pending-record count against a caller-supplied threshold. It reports scope, pending count, configured threshold, remaining count, capacity status, and conflict count. The assessment can be scoped to one connector or the complete Inbox.

This method does not reserve capacity, serialize concurrent producers, reject ingestion, or guarantee that a subsequent write will remain below the threshold. It is an observation for an operator or higher-level admission controller. A future hard quota must be enforced atomically in the Inbox write transaction and must fail closed without deleting or acknowledging existing observations.


## 7. Read-only storage telemetry

The SQLite implementation exposes `get_storage_stats()` as a read-only operational snapshot. It reports pending and acknowledged observation counts, conflict count, main database file bytes, WAL sidecar bytes, SQLite page count and page size, freelist count, allocated page bytes, and reusable page bytes. Metrics may be scoped to one connector or aggregated across the Inbox.

These measurements are diagnostic snapshots, not reservations or hard capacity guarantees. In particular, database file bytes, allocated page bytes, and WAL bytes describe different aspects of storage and must not be added together as if they were disjoint capacity. WAL size can change as SQLite checkpoints and closes connections.

This increment does not impose quotas, delete records, checkpoint the WAL, compact the database, or back up live files. Pending observations and conflict diagnostics remain preserved. Any future capacity enforcement or retention policy requires a separate design with explicit fail-closed behavior and recovery tests.

## 8. State transitions

- `pending → acknowledged`: only after Outbox returns `queued` or `duplicate`.
- `pending → conflict`: only when the same connector/observation identity is reused with different canonical content; preserve both diagnostic context and the original record without overwriting it.
- `pending → quarantined`: only through an explicit, audited operator action or a narrowly defined permanent validation failure policy.
- `acknowledged`, `conflict`, and `quarantined` are terminal in the initial version. No automatic reactivation.

Do not delete acknowledged records in the initial implementation. Retention and compaction require a separate policy and tests.

## 9. Transaction and concurrency requirements

- Use SQLite transactions and a uniqueness constraint as the final deduplication authority.
- Use `BEGIN IMMEDIATE` for write paths that require read/compare/write atomicity.
- Configure WAL and foreign keys; use a bounded, validated SQLite busy timeout (default 10 seconds, configurable per Inbox instance within a 1–30,000 ms range).
- Never hold a SQLite write transaction open while normalizing, calling external connectors, or invoking the Event Outbox.
- Do not claim exactly-once processing. The intended semantics are at-least-once retry with stable identity and deduplication.
- Acknowledgement must be idempotent and must verify the exact connector and observation identity.
- Multi-process behavior must be tested against the same SQLite file; a Python lock is not a cross-process coordination mechanism.

## 10. Failure and recovery semantics

| Failure point | Required result |
|---|---|
| Before Inbox commit | Ingestion is not confirmed; source must retry or retain its own cursor |
| After Inbox commit, before Lifecycle poll | Observation survives restart as pending |
| During normalization | Observation remains pending; safe diagnostic recorded |
| During Outbox enqueue | Observation remains pending |
| Outbox accepted, process crashes before Inbox acknowledgement | Retry; Outbox idempotency returns duplicate; then acknowledge |
| Inbox acknowledgement fails | Keep/re-read pending record; retry safely |
| Same identity, same canonical content | Return duplicate receipt |
| Same identity, different canonical content | Conflict; never overwrite original |
| SQLite unavailable/full/corrupt | Fail closed; do not report durable acceptance |

## 11. Security and provenance

- Preserve `evidence_status` as reported by the source; do not upgrade reported/inferred evidence to observed.
- Validate source-instance identity against the session identity as LO-03 already does.
- Sanitize evidence before durable storage and again at the Event Outbox boundary.
- Keep exception messages and payload fragments out of operational diagnostics.
- Do not treat SHA-256 as source authentication.
- A future external connector must document its authentication mechanism, source cursor semantics, replay behavior, and provenance guarantees.
- Apply explicit path and field allowlists; avoid collecting secrets or entire file contents.

## 12. Compatibility and migration

- Preserve the existing `AgentConnector` abstract contract in the first LO-04 increment.
- Introduce a separate Inbox protocol and SQLite implementation.
- Add an adapter that exposes Inbox records through the Lifecycle's non-destructive `collect_pending()` / `acknowledge()` contract.
- Keep `GenericAgentConnector` as an explicitly non-durable test/input adapter unless a caller explicitly injects a durable Inbox-backed implementation.
- Do not change the existing LO-02 Outbox schema or Publisher behavior as part of LO-04A.

## 13. Acceptance criteria for implementation

1. A committed Inbox observation survives closing and reopening the database.
2. An uncommitted observation is never reported as durably accepted.
3. Duplicate identity with identical canonical content is idempotent.
4. Duplicate identity with changed content produces a conflict and does not mutate the original.
5. Lifecycle acknowledges only after `queued` or `duplicate`.
6. Crash between Outbox enqueue and Inbox acknowledgement is recoverable without duplicate Ledger events.
7. Two independent processes using the same Inbox database cannot corrupt or double-acknowledge records.
8. SQLite write rejection, bounded lock timeout, malformed, oversized, and corrupt-record paths fail closed. A trigger-based write-rejection test is not equivalent to a physical disk-full/`SQLITE_FULL` test; disk-full behavior remains a separate validation item.
9. Existing LO-02 and LO-03 regression suites remain green.
10. No Publisher activation, deployment, production database use, or changes to protected PR #9.

## 14. Explicit non-goals

- Automatic discovery of external agents.
- Capturing ChatGPT conversations, terminal sessions, shell commands, or agent tool calls without real authenticated source connectors.
- Continuous filesystem monitoring.
- Starting Publisher or enabling network delivery.
- Claiming exactly-once delivery.
- Treating an observed event as proof that a WBS task is complete or accepted.


## 15. Verified backup increment

The backup helper in `server/app/agent_connectors/sqlite_backup.py` creates an operator-invoked SQLite snapshot with the SQLite online backup API. It is designed to include committed data represented in the source WAL; copying only the main database file is not an accepted backup procedure.

Before publishing the snapshot, the helper verifies `PRAGMA integrity_check` and confirms that both required LO-04 tables exist. The resulting snapshot is installed at the requested destination with an atomic no-clobber filesystem link. The destination directory must already exist, and an existing destination is never overwritten. Temporary files are removed after success or failure.

The helper reports row counts for the observation and conflict tables. It does not expose a restore operation, replace the active Inbox, delete source rows, purge history, run a checkpoint, or change Publisher state. Backup verification establishes SQLite structural integrity and minimum schema presence; it does not establish source authenticity, off-host durability, or successful application-level recovery.

Operational requirements remain:

- Store backups outside the live Inbox directory and preferably on a separately protected storage volume.
- Protect backup files with filesystem permissions and the same secret-handling discipline as the source database.
- Retain multiple dated snapshots according to an explicit operator policy; this increment does not implement retention or deletion.
- A future restore workflow must restore into a new isolated path, verify integrity and schema, compare expected counts, and run application-level read tests before any controlled cutover.
- Do not overwrite or replace the active Inbox as part of backup verification.
- A successful local backup does not prove off-host disaster recovery; that requires a separately tested copy and restore procedure.


## 16. Isolated restore increment

`restore_inbox_backup(backup_path, destination_path)` restores a verified snapshot into a new SQLite file using SQLite's online backup API. It refuses a missing/invalid backup, a destination directory that does not exist, a destination equal to the source backup, and any pre-existing destination. A temporary file is verified before it is published with an atomic no-clobber link.

The restore verification checks SQLite integrity, required LO-04 tables, and equality of observation/conflict row counts against the source backup. Application-level recovery must additionally open the restored file through `SQLiteObservationInbox`, read pending observations, and compare pending/acknowledged/conflict statistics.

This is an isolated recovery primitive only. It does not change `IA_LAB_OBSERVATION_INBOX_DB`, replace the active database, register connectors, activate Publisher, delete source data, or perform a production cutover. Operators must preserve the original source and backup until an independently approved recovery procedure is complete.

## 17. Read-only backup inventory

`inventory_inbox_backups(directory)` provides a non-destructive inventory of direct-child regular files with the `.sqlite3` suffix. Symlinks and other file types are ignored. Each candidate is checked with the same SQLite integrity and minimum-schema verification used for individual backups.

The result reports candidate, verified, and invalid counts; filename; UTC modification timestamp; file size; and, for verified backups, observation/conflict row counts. Invalid candidates report only a safe error type, not database contents or exception details. A missing or non-directory inventory path fails with `InboxBackupError`.

The inventory is diagnostic only. It does not establish backup freshness against a live source, prove off-host replication, compare backup contents to the active Inbox, enforce retention, or delete/modify files. Operators must not infer recoverability solely from a valid SQLite integrity check; application-level isolated restore remains a separate verification step.

## 18. Retention and recovery policy gate

Retention is not implemented by the backup helper or inventory operation. No default age, backup-count target, storage quota, or deletion schedule is implied by this contract. Those values depend on an operator-approved recovery objective and available storage; selecting them in code without that decision would create an ungrounded data-loss policy.

Before any retention executor is implemented, an operator must explicitly approve and record:

- the recovery point objective (maximum acceptable observation-data loss);
- the recovery time objective (maximum acceptable restoration time);
- the minimum number of verified local restore points;
- the maximum backup age and any required daily/weekly/monthly coverage;
- the required off-host or separately protected copy and its verification cadence;
- the storage budget, warning threshold, and hard-stop behavior;
- the treatment of pending, acknowledged, and conflict records, including any legal or audit hold;
- who may authorize deletion and how that authorization is recorded.

Until those decisions exist, the permitted behavior is inventory, verification, backup creation, and isolated restore only. No component may automatically delete, overwrite, rotate, prune, compact, or move a backup or Inbox record to recover space. A capacity warning must not silently become a destructive cleanup action.

A future retention planner should first produce a read-only proposal identifying each candidate by stable filename and verified status, its age, size, and the restore points that would remain. It must preserve the operator-defined minimum verified restore points and must never treat an invalid backup as a valid recovery point. The planner must not mutate the filesystem.

A future deletion executor, if separately approved, must require an explicit allowlist of exact backup files, re-check the inventory immediately before deletion, reject symlinks and path escapes, refuse deletion if the minimum verified restore-point count would be violated, and emit an auditable result. It must not run as part of API startup, Inbox ingestion, backup creation, inventory, or restore. Any deletion failure must be reported; it must not trigger broader cleanup.

Off-host durability is a separate acceptance gate. A copy is not considered off-host verified merely because it exists at another directory or volume on the same machine. The recovery exercise must retrieve the copy from the independently protected destination, verify it, restore it to a new isolated path, open it through `SQLiteObservationInbox`, and compare application-level pending/acknowledged/conflict statistics. No active-database cutover is included in that exercise.

Acceptance evidence for a future operational policy must include the approved policy values, read-only retention-plan tests, deletion guard tests (if deletion is authorized), an independently sourced restore drill, and a documented operator recovery procedure. Until then, retention and off-host disaster recovery remain unimplemented and must be reported as such.


Backup verification and isolated restore open the completed snapshot with SQLite's read-only immutable URI mode. This avoids creating or modifying SQLite WAL/shared-memory sidecar files while inspecting a backup artifact. This mode is appropriate here because the backup helper publishes a self-contained snapshot through SQLite's online backup API; it is not a substitute for backing up a live WAL database by copying only its main file. Live Inbox databases must continue to be backed up through the online backup API so committed WAL transactions are included.

## 19. Read-only retention planner

`plan_inbox_backup_retention(inventory, max_age_days=..., min_verified_restore_points=..., now=...)` produces a review proposal from a previously generated backup inventory. Both policy values are mandatory keyword inputs; the function defines no defaults and does not recommend policy values. The clock may be supplied for deterministic evaluation and must be timezone-aware.

The planner considers only entries explicitly marked verified. Invalid backups are listed separately and are never proposed as valid restore points. It protects the newest configured minimum number of verified restore points, then identifies older verified backups beyond the configured age threshold as review candidates.

Every candidate is marked `deletion_authorized: false`. The result explicitly reports `deletion_performed: false` and `deletion_authorized: false`. The planner performs no filesystem writes, moves, renames, or deletes. A review candidate is not a deletion recommendation or authorization; it is an input to a separately approved operator decision. The planner does not enforce RPO/RTO, off-host replication, backup coverage cadence, or storage quotas. The result also reports `minimum_restore_points_satisfied` and `restore_point_shortfall`; when the verified inventory is smaller than the configured minimum, the shortfall is explicit and no missing restore point is fabricated.

This is a deterministic policy-evaluation primitive, not an operational retention policy. Its values must come from an approved policy before operational use. The separate deletion-executor gate in section 18 remains in force.
