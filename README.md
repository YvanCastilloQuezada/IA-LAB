# IA-LAB

Independent laboratory for AI experimentation, model evaluation, benchmarking and calibration supporting ARKI-related workflows.

## Mission

Provide a reproducible, evidence-driven environment to evaluate local and remote AI models, compare inference runtimes, calibrate prompts and parameters, and preserve experiment provenance.

IA-LAB is an independent repository. It does not replace or become the parent of `sicl-web`, `sicl-core`, or `arki-recovery-engine`.

## Operating principles

- **Evidence before conclusions:** no performance or quality claim without recorded inputs, outputs and measurement conditions.
- **Reproducibility:** preserve experiment definitions, model/runtime versions, hardware context, dataset and battery hashes, parameters and raw results.
- **Source isolation:** do not modify source repositories as part of laboratory experiments.
- **Controlled comparison:** compare models using the same battery, prompt, runtime conditions and scoring protocol unless a documented experiment explicitly tests a changed variable.
- **No silent substitution:** missing data, failed runs and incomplete measurements remain visible.
- **Data minimization:** do not commit model weights, credentials, private datasets or machine-specific secrets.

## Initial scope

1. Model and runtime inventory.
2. Evaluation batteries and dataset manifests.
3. A/B prompt and parameter calibration.
4. Performance benchmarks.
5. Result capture, analysis and reporting.
6. Adapters for local inference runtimes.

## Roadmap

The consolidated execution plan for IA-LAB and its bidirectional integration with IA-ARE is maintained in [ROADMAP_IA-LAB_IA-ARE.md](docs/ROADMAP_IA-LAB_IA-ARE.md). It defines phases F0–F10, evidence gates, memory architecture, ARE-EVAL consolidation, calibration, training, Copilot and release governance. Roadmap status is not implementation status.

## Repository map

See [AI-LAB_CHARTER.md](docs/AI-LAB_CHARTER.md) for governance and [docs/REPOSITORY_STRUCTURE.md](docs/REPOSITORY_STRUCTURE.md) for the directory contract.

## Status

Repository initialized. No model has been benchmarked or certified by this repository merely by its creation. Existing experiments must be imported with provenance and hash verification before being treated as canonical.
