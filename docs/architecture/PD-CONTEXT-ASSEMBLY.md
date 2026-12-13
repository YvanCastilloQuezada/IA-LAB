# Project Director — Deterministic Context Assembly

## Purpose

Build a bounded, reproducible task packet from explicit Project Director records.
The packet gives an assigned specialist the context needed for its specific
contract without handing it the entire project database or unrelated history.

## Inputs

- Mandatory task contract: task identity, objective, scope, constraints, dependencies,
  acceptance criteria, required evidence, assigned agent/resource and lease.
- Optional project identity and approved scope.
- Explicit WBS item snapshots, with dependency references.
- Explicit decision records.
- Evidence metadata.
- Recent activity metadata.

No database scan, semantic retrieval, external lookup or model inference occurs in
this module. Callers must provide the records they are authorized to expose.

## Selection and trust rules

1. The task contract is mandatory and is never silently truncated.
2. WBS context is restricted to explicitly referenced scope/dependencies and their
   dependency closure, with deterministic ordering and a configurable item limit.
3. Only decisions linked to the task or selected WBS items are considered.
4. Rejected, superseded and revoked decisions are excluded.
5. Only evidence marked `verified` by a verifier different from the assigned executor
   is eligible. Evidence payloads are never copied into the packet; only provenance
   metadata is included.
6. Secret-like keys and common credential assignments in free text are redacted.
7. Recent activity is restricted to the task and selected WBS items.
8. The packet is deterministic for identical input records and policy limits.

## Bounded context

The default limit is 48,000 serialized characters, not model tokens. Character
count is not an estimate of token count. The runtime adapter must apply its own
model tokenizer and context-window budget before inference.

When the limit is exceeded, low-priority sections are removed in this order:
recent activity, verified evidence metadata, decisions, then WBS context. The task
contract is never truncated. If the mandatory project/task data alone exceeds the
limit, assembly fails closed.

The result includes the exact serialized packet, SHA-256 digest, character count and
an omission manifest. The digest identifies the packet bytes; it does not prove the
truth or correctness of the source records.

## Explicit non-capabilities

This module does not authenticate callers, query SQLite, authorize access to source
records, validate the authenticity of a verifier, estimate tokens, call models,
launch agents, or grant tool/filesystem permissions. These responsibilities belong
to the authenticated Project Director service and the future execution gateway.

## Validation

Focused tests: `tests/test_project_director_context.py`.
They cover deterministic serialization, WBS dependency closure, evidence filtering,
redaction, mandatory-contract protection and context-size limits.
