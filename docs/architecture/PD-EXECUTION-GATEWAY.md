# Project Director — Execution Gateway

## Purpose

The gateway is the mandatory authorization boundary between a specialist agent
and host-provided execution tools. It enforces role tool allowlists, assigned agent
identity, persisted contract/lease identity, active lease expiry, input bounds and
an explicit handler registry.

## Trust boundary

- Agents submit a registered tool name and JSON object only.
- The host registers trusted Python handlers. An agent cannot supply code, imports,
  executable paths or shell command strings for dispatch.
- The gateway rejects unknown tools and tools absent from the assigned role's
  `allowed_tools`.
- Project Director role execution is denied to specialist LLM agents.
- A write handler must declare a write scope present in the assigned role's
  `write_scopes`. The `project_control_plane` scope is always denied.
- The scheduler's persisted contract and lease must identify the same task, agent
  and lease. The lease must be active and unexpired at authorization time.
- Workspace paths must be relative, remain under the resolved workspace root, and
  must not enter protected control-plane or VCS/environment directories.
- Host handlers can call `resolve_task_path(task_id, relative_path)` to enforce the
  contract's exact path grants. Directory grants must end in `/`; broad directory
  access is therefore explicit. Symbolic-link components are rejected.
- Optional invocation audit records tool, actor, role, lease, status, timestamps
  and a digest of input. It does not store raw input or handler output.

## Explicit limitations

This increment does not launch subprocesses, run arbitrary shell, enforce OS-level
sandboxing, isolate network access, implement per-file WBS scopes, or authenticate
the caller. The gateway must be called only by a trusted host service; a future
API must authenticate the caller before reaching it.

The current write-scope policy is role-wide, while `resolve_task_path` adds an
explicit task-contract path check for handlers that use it. The gateway cannot
force arbitrary registered Python handlers to call that helper. Every production
file handler must use it and operate in a dedicated worktree. The path resolver
is a policy helper, not a complete filesystem sandbox. A malicious concurrent
filesystem mutation still requires OS/container isolation to eliminate TOCTOU risk.

## Validation

Run `tests/test_project_director_gateway.py`, then all Project Director tests and
the full backend suite. Do not treat the gateway as production execution until
host authentication, per-task path scopes, OS isolation, cancellation and process
resource limits are implemented.
