# Repository Structure

This document defines the initial directory contract. Directories are created when their first tracked file is added; empty directories are not represented in Git.

```text
IA-LAB/
├── README.md
├── .gitignore
├── docs/
│   ├── AI-LAB_CHARTER.md
│   └── REPOSITORY_STRUCTURE.md
├── inventory/
│   ├── models/
│   ├── runtimes/
│   └── hardware/
├── experiments/
│   └── <experiment-id>/
│       ├── EXPERIMENT.md
│       ├── manifest.json
│       ├── inputs/
│       ├── raw/
│       ├── validation/
│       └── report/
├── evaluation/
│   ├── batteries/
│   ├── rubrics/
│   └── harnesses/
├── calibration/
│   ├── prompts/
│   └── ab-tests/
├── benchmarks/
│   ├── inference/
│   └── resource-usage/
├── datasets/
│   ├── manifests/
│   └── schemas/
├── runtime/
│   ├── llama-cpp/
│   ├── ollama/
│   └── adapters/
├── results/
│   ├── summaries/
│   └── releases/
├── scripts/
└── tests/
```

## Directory responsibilities

| Directory | Contract |
|---|---|
| `inventory/models` | Model metadata, artifact references, checksums, licenses; no weight files |
| `inventory/runtimes` | Runtime versions, capabilities and reproducible configuration |
| `inventory/hardware` | Machine, CPU, GPU, RAM, driver and OS inventories |
| `experiments` | One isolated, traceable folder per formal experiment |
| `evaluation/batteries` | Versioned test batteries; original source files remain unchanged |
| `evaluation/rubrics` | Scoring criteria, dimensions, formulas and evaluator guidance |
| `evaluation/harnesses` | Execution and validation code |
| `calibration` | Prompt, parameter and A/B calibration experiments |
| `benchmarks` | Latency, throughput, token rate, memory and resource measurements |
| `datasets` | Dataset schemas and manifests; large/private data stored externally |
| `runtime` | Runtime-specific launchers and adapters |
| `results` | Curated summaries and explicitly versioned reports |
| `scripts` | Reusable operational commands |
| `tests` | Automated tests for harnesses, schemas and analysis code |

## Experiment package minimum

Each formal experiment should contain:

1. `EXPERIMENT.md`: question, hypothesis, scope, method and acceptance criteria.
2. `manifest.json`: machine-readable identity and exact inputs.
3. `inputs/`: immutable copies or references to input artifacts, with hashes.
4. `raw/`: unmodified run outputs and logs.
5. `validation/`: protocol checks, hash checks and validation results.
6. `report/`: metrics, interpretation, limitations and conclusion.

Do not create a formal experiment folder for an informal scratch test unless it is later promoted. Promotion requires reconstructing provenance; if that is impossible, label the result exploratory and non-reproducible.

## Naming

- Experiment IDs: `AILAB-YYYYMMDD-NNN-short-name`.
- Battery versions: explicit semantic or dated version; never overwrite a published version.
- Result files: include experiment ID and artifact type.
- Hash manifests: use SHA-256.
- Machine-specific paths and secrets: keep outside tracked files.

## Import policy

Existing AI evaluation material is imported only after an inventory and provenance audit. Preserve original filenames and hashes. Do not assume that similarly named batteries are identical or that a later file is authoritative without evidence.
