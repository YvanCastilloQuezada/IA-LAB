# IA-LAB API contracts

## Purpose

All frontend modules must consume backend capabilities through the shared client at
`client/src/lib/api.ts`. A page or module must not create its own ad-hoc `fetch`
wrapper or silently reinterpret API errors.

## Current endpoints

| Endpoint | Purpose | Current response contract |
|---|---|---|
| `GET /api/health` | API availability and version | `{ status, service, version }` |
| `GET /api/system/gpus` | Point-in-time physical GPU telemetry | `{ available, reason?, devices[] }` |
| `GET /api/runtimes` | Configured runtime health and served models | `{ configured, runtimes[] }` |
| `GET /api/models` | Models exposed by healthy runtimes | `{ models[] }` |
| `POST /api/chat/completions` | Non-streaming OpenAI-compatible inference proxy | `{ runtime_id, upstream_status, response }` |

The shared client exports typed methods for these endpoints and normalizes failures
as `ApiError`. A network failure has status `0`; an HTTP failure preserves the
HTTP status and server detail.

## Rules for new capabilities

1. Keep endpoint paths and request/response types in the shared API layer.
2. Use explicit domain types; avoid `any` and opaque success flags.
3. Distinguish unavailable, unconfigured, disabled, unhealthy, and failed states.
4. Never fabricate telemetry, model inventory, run progress, or benchmark results.
5. Keep GPU identity tied to UUID. Never aggregate VRAM across physical devices.
6. Use read-only endpoints for discovery. Mutating operations require explicit
   authorization, validation, audit metadata, and tests.
7. Long-running work must become a tracked job/resource with status and evidence;
   do not hold a normal HTTP request open for training or full evaluation.
8. Preserve raw experiment inputs, effective configuration, timestamps, artifact
   hashes, and failure details for reproducibility.
9. Do not make IA-LAB depend on ARKI/SICL packages or services.

## Shared domain boundaries

- **System**: health, host capabilities, GPU inventory and telemetry.
- **Runtime**: configured runtime discovery, health, model exposure and inference.
- **Model**: model metadata, artifact identity, integrity and compatibility.
- **Experiment**: immutable experiment definition, runs, status and provenance.
- **Evaluation**: batteries, protocols, execution jobs, results and regression.
- **Evidence**: manifests, hashes, raw measurements and reproducible reports.
- **Memory**: sources, ingestion, retrieval and continuity; separate from GPU telemetry.

These are domain boundaries, not a claim that all corresponding endpoints already
exist. Implement each domain only when its persistence, lifecycle, validation and
acceptance tests are defined.
