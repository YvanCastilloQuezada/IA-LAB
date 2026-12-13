# IA-LAB — LO-02: Local Observer Outbox Integration

## Objective

Integrate Local Observer V2 and normalized LO-03 connector observations
through one shared SQLiteEventOutbox.

The central Activity Ledger remains unchanged. Local ingestion does not
write directly to the central Ledger.

## Architecture

- `main.py` creates one SQLiteEventOutbox instance.
- The shared instance is injected into the SQLite connector sink and
  ObservationService.
- Local Observer persists scan events into the Outbox.
- ObservationService acknowledges connector observations only when the
  Outbox returns `queued` or `duplicate`.
- AgentEventLedgerBridge rejects malformed receipts and unknown statuses.
- The Publisher is the only outbound path from the local Outbox to the
  central Activity Ledger.

## Identity and delivery semantics

- `outbox_id` identifies the local Outbox row.
- `idempotency_key` identifies the logical event for deduplication.
- `event_id` remains null when the input contract does not supply an event ID.
- `ledger_event_id` is assigned only after central Publisher acknowledgment.
- `queued` and `duplicate` are accepted local persistence outcomes.
- `conflict`, malformed receipts, unknown statuses, and failures are not
  acknowledged as successful connector observations.

## Database configuration

Set `IA_LAB_OUTBOX_DB` to a durable, writable SQLite database path.

Keep this database separate from `IA_LAB_MEMORY_DB`.

## Publisher activation boundary

The Publisher is a separate process. It is not started by application
startup, Local Observer, or ObservationService.

Publishing is disabled unless `IA_LAB_PUBLISH` is explicitly enabled.
The CLI supports one-shot publishing and continuous operation with
controlled shutdown. No systemd unit or automatic deployment is included
in this integration.

Do not activate publishing until the central Ledger URL, authentication,
authorization, and endpoint contract have been reviewed in the target
environment.

## Validation performed

Validation was executed in the integration worktree using its Python 3.12
virtual environment.

- Focused LO-02 regression: 100 passed.
- Complete server test suite: 162 passed.
- Publisher tests: 53 passed.
- Python compileall: passed.
- `git diff --check`: passed.
- Local Observer persistence endpoint: queued on first request and duplicate
  on the second request, retaining the same Outbox row.
- Outbox acceptance check: one pending row, zero delivered rows.
- No live central Ledger publish or deployment was performed.

A Starlette deprecation warning concerning the use of httpx with
`starlette.testclient` was emitted during tests. It did not cause test failure.

## Scope boundaries

- This integration does not modify the central Activity Ledger schema.
- This integration does not activate the Publisher.
- This integration does not add a systemd service.
- This integration does not merge into `main`.
- This integration is prepared on its own branch based on the project
  direction PR snapshot.

## Integration branch

`integration/local-observer-publisher`

Base commit:

`54657857863fe452c09b6db425a1472dab730b5b`
