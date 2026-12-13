# Project Director — Read-only Project Memory Repository

## Purpose

Connect deterministic Context Assembly to the existing IA-LAB Project Memory SQLite database without introducing a second memory store or changing its schema.

## Boundary

- Opens the configured database with SQLite `mode=ro` and `PRAGMA query_only=ON`.
- Does not create directories, tables, indexes, migrations, or seed rows.
- Reads WBS items from `project_items` and activity metadata from `project_activity_events`.
- Uses the Context Assembly module to compute dependency closure and the final bounded packet.
- Reads only activity linked to WBS items included in the task context.
- Fails closed when the database, required tables, JSON fields, or configured bounds are invalid.

## Deliberate exclusions

The current Project Memory schema does not provide an independent verified-evidence ledger. The adapter therefore sends no evidence to Context Assembly. The WBS `decision` field is descriptive task metadata, not an approved decision registry, and is not promoted to a decision record.

## Output

The returned object contains the normal context packet, serialized bytes, SHA-256, and a source manifest identifying the database, read-only mode, counts, scan truncation, and unsupported source categories.

## Acceptance tests

- Dependency closure and linked activity are included.
- Database bytes remain unchanged after context assembly.
- Missing databases, invalid stored JSON, and WBS over-limit conditions fail closed.
