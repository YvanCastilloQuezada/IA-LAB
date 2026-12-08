# AI-LAB Charter

**Repository:** `YvanCastilloQuezada/IA-LAB`  
**Default branch:** `main`  
**Status:** Initial governance baseline  
**Scope:** Independent AI experimentation, evaluation, benchmarking and calibration

## 1. Purpose

IA-LAB is the controlled environment for designing, executing, measuring and documenting AI experiments relevant to ARKI and related engineering workflows.

Its purpose is not to host production application code. It exists to answer empirical questions about models, runtimes, prompts, datasets, evaluation methods and hardware performance.

## 2. Boundaries

IA-LAB is independent from:

- `sicl-web`
- `sicl-core`
- `arki-recovery-engine`
- Other ARKI production or recovery repositories

Experiments may read, reference or test against snapshots of those projects. They must not modify their source repositories as an incidental effect of laboratory execution.

Any source extraction must record the source repository, commit SHA, extraction date, selected paths and content hashes. Imported code is not automatically canonical or approved for production use.

## 3. Non-negotiable controls

### 3.1 Evidence before conclusions

No model ranking, capability claim, speed claim or quality claim is accepted without traceable evidence. A dashboard, label or successful process exit is not sufficient by itself.

### 3.2 Reproducibility

Every formal experiment records, as applicable:

- Experiment ID and objective.
- Model name, exact artifact/version and SHA-256.
- Runtime and version, launch configuration and relevant environment.
- Hardware and operating-system context.
- Dataset/battery identity, version and SHA-256.
- Prompt/template and SHA-256.
- Parameters, seeds and concurrency.
- Raw outputs, errors, timestamps and measurement units.
- Scoring rubric, evaluator/version and derived metrics.

### 3.3 Controlled comparison

A/B comparisons hold all non-target variables constant. If a variable changes, the experiment must identify it and explain why the comparison remains meaningful.

A model comparison using different batteries, prompts, quantizations, context limits or runtime settings must not be presented as a controlled head-to-head result.

### 3.4 Failure transparency

Failed, partial, timed-out, skipped and invalid runs remain recorded. Do not silently discard inconvenient results or convert missing measurements into zero.

### 3.5 Immutable source evidence

Original batteries, source documents and raw result files are preserved. Corrections or normalized derivatives are separate artifacts with explicit lineage; never overwrite the original evidence.

### 3.6 Security and data minimization

Never commit credentials, tokens, private keys, personal data without authorization, private datasets, local environment files or model weights. Use placeholders in examples.

## 4. Experiment lifecycle

1. **Propose:** state the question, hypothesis, scope and success criteria.
2. **Freeze inputs:** identify model artifacts, battery, prompt, runtime and parameters.
3. **Preflight:** verify hashes, dependencies, hardware visibility and endpoint health.
4. **Execute:** run the declared protocol and capture raw evidence.
5. **Validate:** check completeness, errors, consistency and protocol compliance.
6. **Analyze:** compute metrics using a versioned method.
7. **Report:** state findings, limitations, anomalies and reproducibility instructions.
8. **Archive:** preserve manifests, hashes, raw outputs and report.

A result is not considered validated merely because an inference endpoint returned HTTP 200 or a test command exited successfully.

## 5. Evidence states

Use explicit states:

- `DRAFT`: proposal or incomplete setup.
- `READY`: inputs and preflight checks are documented.
- `RUNNING`: execution in progress.
- `PASS`: declared protocol completed and validation criteria passed.
- `FAIL`: protocol or validation criteria failed.
- `PARTIAL`: some evidence exists, but required coverage is missing.
- `INVALID`: comparison or run violated the declared protocol.
- `FROZEN`: evidence package is closed against silent modification.

Never infer `PASS` from absence of an error. State transitions require evidence.

## 6. Model and runtime policy

- Identify exact model artifacts; model family names alone are insufficient.
- Record quantization, context size, tokenizer/template where known.
- Treat runtime configuration as part of the experiment.
- Do not assume separate GPU memories can be pooled.
- Record device placement and actual VRAM use; do not infer them from configured flags.
- Keep model weights outside Git. Track references, checksums, licenses and acquisition metadata.

## 7. Results and claims

Reports distinguish:

- Observed facts.
- Calculated metrics.
- Evaluator judgments.
- Interpretations and hypotheses.
- Unknown or unmeasured dimensions.

Every aggregate score must identify its formula, weights, denominator and treatment of invalid or missing answers. Do not compare scores produced by different rubrics without an explicit calibration.

## 8. Change control

- Use focused branches and small, reviewable changes.
- Do not use broad staging such as `git add .` in mixed working trees.
- Do not rewrite or delete evidence to make a result appear cleaner.
- Preserve original batteries and baselines.
- Require regression evidence for changes to evaluation harnesses or scoring logic.
- Record material protocol changes as new versions.

## 9. Initial exclusions

Until separately approved, IA-LAB does not:

- Deploy models into production.
- Modify ARKI production repositories.
- Store model binaries or large weights in Git.
- Certify a model for architectural, geometric, legal, safety-critical or other high-consequence decisions.
- Treat generated output as verified truth without independent validation.

## 10. Definition of done for a formal experiment

A formal experiment is complete only when its manifest, input hashes, execution logs, raw outputs, validation results, metrics and report are present and mutually traceable. If any required element is missing, mark the experiment `PARTIAL` or `INVALID`, not `PASS`.
