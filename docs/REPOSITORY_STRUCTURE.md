# Repository Structure

This document defines the target directory contract for the independent IA-LAB product. It includes the complete application and all product-owned code: frontend, backend, APIs, services, runtimes, training, evaluation, memory, experiments and operational tooling.

A directory shown below is an architectural responsibility, not proof that its implementation is complete. Git does not track empty directories. The actual implementation status must be established from tracked files, dependency resolution, tests and runtime evidence.

## Target structure

```text
IA-LAB/
├── README.md
├── .gitignore
├── client/                    # Web application and user interface
│   ├── src/
│   └── tests/
├── server/                    # Backend, APIs and application services
│   ├── src/
│   └── tests/
├── docs/
│   ├── AI-LAB_CHARTER.md
│   ├── REPOSITORY_STRUCTURE.md
│   └── architecture/
├── inventory/
│   ├── models/
│   ├── runtimes/
│   └── hardware/
├── runtime/
│   ├── llama-cpp/
│   ├── ollama/
│   └── adapters/
├── training/
│   ├── datasets/
│   ├── pipelines/
│   └── runs/
├── evaluation/
│   ├── batteries/
│   ├── rubrics/
│   ├── harnesses/
│   └── memory/
├── memory/
│   ├── stores/
│   ├── retrieval/
│   ├── indexing/
│   └── evaluation/
├── calibration/
│   ├── prompts/
│   └── ab-tests/
├── experiments/
│   └── <experiment-id>/
│       ├── EXPERIMENT.md
│       ├── manifest.json
│       ├── inputs/
│       ├── raw/
│       ├── validation/
│       └── report/
├── benchmarks/
│   ├── inference/
│   └── resource-usage/
├── datasets/
│   ├── manifests/
│   └── schemas/
├── results/
│   ├── summaries/
│   └── releases/
├── scripts/
└── tests/
```

## Directory responsibilities

| Directory | Responsibility |
|---|---|
| `client` | IA-LAB web application, navigation, dashboards, module interfaces and client-side state |
| `server` | IA-LAB APIs, backend services, domain logic, persistence adapters and orchestration |
| `docs` | Charter, architecture, decisions, contracts, migration records and operating manuals |
| `inventory/models` | Model metadata, artifact references, checksums and licenses; no large weight files |
| `inventory/runtimes` | Runtime versions, capabilities and reproducible configuration |
| `inventory/hardware` | Machine, CPU, GPU, RAM, driver and operating-system inventories |
| `runtime` | Runtime-specific launchers, adapters and inference-engine integration |
| `training` | Dataset preparation, training/fine-tuning pipelines, configurations and run metadata |
| `evaluation/batteries` | Versioned evaluation batteries; original source files remain unchanged |
| `evaluation/rubrics` | Scoring criteria, dimensions, formulas and evaluator guidance |
| `evaluation/harnesses` | General evaluation execution, validation and reporting code |
| `evaluation/memory` | Memory-related evaluation assets and protocols; distinct from memory product implementation |
| `memory` | IA-LAB memory systems, stores, indexing, retrieval, continuity and evaluation implementation |
| `calibration` | Prompt, parameter and A/B calibration experiments |
| `experiments` | One isolated, traceable folder per formal experiment |
| `benchmarks` | Latency, throughput, token rate, memory and resource measurements |
| `datasets` | Dataset schemas and manifests; large/private data stored externally |
| `results` | Curated summaries, evidence packages and explicitly versioned reports |
| `scripts` | Reusable, documented operational commands |
| `tests` | Cross-component tests, schemas, analysis and repository-level regression |

## Application architecture rules

1. The application in `client/` and `server/` belongs to IA-LAB and must run without requiring `sicl-web`, `sicl-core`, `arki-recovery-engine` or another ARKI repository.
2. Client/server communication uses explicit, versioned API contracts. UI screens must consume real service state; they must not fabricate operational status.
3. Runtime, training, evaluation and memory capabilities are exposed through defined service/domain contracts rather than imports tied to another repository's internal paths.
4. Configuration is environment-driven. Secrets and machine-specific paths remain outside tracked source.
5. Each service and module has appropriate unit, integration and regression tests. End-to-end checks verify the integrated application.
6. IA-ARE interoperability is an explicit adapter/integration boundary. It is not a prerequisite for starting or operating IA-LAB's core application.

## Experiment package minimum

Each formal experiment should contain:

1. `EXPERIMENT.md`: question, hypothesis, scope, method and acceptance criteria.
2. `manifest.json`: machine-readable identity and exact inputs.
3. `inputs/`: immutable copies or references to input artifacts, with hashes.
4. `raw/`: unmodified run outputs and logs.
5. `validation/`: protocol checks, hash checks and validation results.
6. `report/`: metrics, interpretation, limitations and conclusion.

Do not create a formal experiment folder for an informal scratch test unless it is later promoted. Promotion requires reconstructing provenance; if that is impossible, label the result exploratory and non-reproducible.

## Import and migration policy

All code and assets that belong to IA-LAB must be converged into this repository and integrated into the independent product architecture.

Before importing from another repository:

- Identify the exact source repository, branch/commit and paths.
- Classify each component as IA-LAB-owned, reusable/shared, ARKI/IA-ARE-specific, external dependency, data or generated artifact.
- Record source commit, extraction date, original path, license where applicable and SHA-256.
- Inspect imports, runtime assumptions, configuration, services, schemas and data dependencies.
- Adapt the component to IA-LAB contracts; do not preserve accidental dependencies on the source repository.
- Add or adapt tests and execute the relevant regression suite.
- Record imported, adapted, replaced, excluded and pending components in a migration manifest.

Do not copy entire repositories blindly. Do not silently omit functionality or evidence. Code exclusive to ARKI/IA-ARE is not part of IA-LAB's core; reusable generic components may be adapted with provenance and license checks. A file copy alone does not constitute a completed migration.

## Naming and integrity

- Experiment IDs: `AILAB-YYYYMMDD-NNN-short-name`.
- Battery versions: explicit semantic or dated version; never overwrite a published version.
- Result files: include experiment ID and artifact type.
- Hash manifests: use SHA-256.
- Machine-specific paths, secrets and large model weights: keep outside tracked source.
- Preserve original evidence. Derived or normalized artifacts must have separate names and explicit lineage.

## Implementation status

The target structure is not a completion checklist by itself. For every directory or module, report one of: implemented and tested, implemented but unverified, partially implemented, planned, or intentionally excluded with justification. A folder, menu item, page or documentation entry does not prove an operational capability.
