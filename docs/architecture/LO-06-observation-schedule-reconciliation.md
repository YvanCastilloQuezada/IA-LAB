# LO-06 — Observation / Schedule Reconciliation Contract

## Purpose

LO-06 defines a read-only reconciliation between immutable schedule facts and explicitly WBS-linked observation events. It answers whether the timestamps of recorded activity align with the planned window for each work item. It does not measure completion, productivity, effort, or percentage progress.

## Inputs and authority

- Work-item identity, planned start/finish, actual start/finish, status, and schedule baseline come from the Project Director registry and its schedule snapshots.
- Activity records come only from `project_activity_events` rows whose `work_item_id` exactly matches the work item.
- Event time is the persisted `created_at` timestamp. Payload text, summary wording, actor declarations, file paths, and model-generated interpretations are not schedule facts.
- The approved immutable baseline remains the comparison authority when a baseline is explicitly selected. Current planned dates must not silently replace baseline dates in a baseline-scoped report.

## Reconciliation signals

For each work item in scope, the report may expose:

1. `observed_event_count`: number of explicitly linked events in the queried interval.
2. `first_observed_at` and `last_observed_at`: minimum and maximum valid persisted event timestamps.
3. `activity_before_plan`: linked events before planned start.
4. `activity_within_plan`: linked events within the inclusive planned date window.
5. `activity_after_plan`: linked events after planned finish.
6. `timestamp_quality`: counts of valid and invalid/unparseable event timestamps.
7. `coverage_status`: `unknown` unless a separately authenticated source-coverage contract proves the relevant source and interval were observed.

Date-window comparisons use the project's existing inclusive calendar-day convention. Timestamp instants must be normalized to UTC for ordering; conversion to a project-local calendar date requires an explicit configured timezone. No timezone may be guessed.

## Interpretation rules

- Events before or after a planned window are temporal signals, not proof of schedule deviation cause.
- No linked events means `no_linked_observations`, not inactivity, non-performance, or delay.
- A nonzero event count does not prove work started, advanced, finished, was verified, or was accepted.
- Events with no `work_item_id` are not attributed to any WBS item.
- An event linked to one WBS item must not be propagated to its parent, children, dependencies, or adjacent tasks without an explicit, separately evidenced relationship.
- Event volume must never be converted into percentage completion, earned value, remaining duration, or a forecast date.
- Missing, invalid, or timezone-ambiguous timestamps must remain visible as data-quality limitations; they must not be silently dropped from the report's quality counts.

## API and persistence boundary

The first implementation should be a read-only report endpoint. It must not:
- write to `project_items`, baselines, proposals, decisions, or activity events;
- change task status, maturity, actual dates, evidence, owner, or dependencies;
- create a baseline or schedule proposal;
- start a watcher, connector, collector, or Publisher;
- infer source coverage from the existence or absence of events.

The endpoint must validate item/baseline identifiers, bound pagination and date ranges, use parameterized SQL, and return deterministic ordering. If a baseline is requested, verify its stored SHA-256 before using its snapshot. If integrity verification fails, fail closed with HTTP 409.

## Required tests

- Exact WBS linkage only; unlinked events are excluded.
- Events before, within, and after an inclusive planned window.
- Empty event set reports unknown coverage and does not imply inactivity.
- Invalid timestamps are counted and surfaced.
- UTC offsets that represent the same instant order consistently.
- No implicit project timezone assumption.
- Baseline digest mismatch fails closed.
- Pagination is stable under concurrent append-only event insertion.
- Read-only request leaves schedule, task state, baseline, decisions, and activity rows unchanged.
- Missing or excluded baseline items are represented explicitly, not silently fabricated.
- No event count or timestamp pattern is converted to progress or forecast.

## Acceptance boundary

LO-06 is complete only when the report is deterministic, read-only, scoped to explicit WBS links, and its limitations are represented in the response. This contract does not authorize automatic replanning or task-state mutation.
