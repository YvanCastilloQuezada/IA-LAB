"""Policy-enforcing execution boundary for Project Director specialist agents.

The gateway dispatches only host-registered Python handlers. It never accepts
shell commands, imports modules named by an agent, or grants control-plane access.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping
import json
import os
import sqlite3
import uuid

from .project_director_team import ROLE_CATALOG, Role


class GatewayDenied(PermissionError):
    """Raised when an agent request violates an execution policy."""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    write_scope: str | None = None
    max_input_bytes: int = 64_000


@dataclass(frozen=True)
class ToolResult:
    invocation_id: str
    tool_name: str
    status: str
    output: Any


ToolHandler = Callable[[Mapping[str, Any]], Any]


PROTECTED_PARTS = frozenset({
    ".git", ".venv", "venv", "__pycache__", ".env",
})
PROTECTED_PREFIXES = (
    "server/app/project_director_",
    "server/data/",
    "server/migrations/",
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise GatewayDenied("lease timestamp is not timezone-aware")
    return parsed.astimezone(timezone.utc)


def _json_size(value: Mapping[str, Any]) -> int:
    try:
        return len(json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8"))
    except (TypeError, ValueError) as exc:
        raise GatewayDenied("tool input must be JSON-serializable") from exc


class ProjectDirectorGateway:
    """Authorize and dispatch an explicitly registered tool for a live lease.

    The caller supplies a trusted workspace root and handlers at construction.
    Agent input can select only a registered tool name and JSON arguments.
    """

    def __init__(
        self,
        *,
        scheduler: Any,
        workspace_root: str | Path,
        handlers: Mapping[str, tuple[ToolSpec, ToolHandler]],
        audit_db_path: str | Path | None = None,
        now: Callable[[], datetime] = _utc_now,
    ) -> None:
        self.scheduler = scheduler
        self.workspace_root = Path(workspace_root).resolve(strict=True)
        if not self.workspace_root.is_dir():
            raise ValueError("workspace_root must be an existing directory")
        self.handlers = dict(handlers)
        self.now = now
        if len(self.handlers) != len(set(self.handlers)):
            raise ValueError("duplicate tool registration")
        for name, (spec, handler) in self.handlers.items():
            if name != spec.name or not callable(handler):
                raise ValueError("handler registry key/spec mismatch")
            if not name or spec.max_input_bytes < 1:
                raise ValueError("invalid tool specification")
        self.audit_db_path = Path(audit_db_path) if audit_db_path else None
        if self.audit_db_path:
            self.audit_db_path.parent.mkdir(parents=True, exist_ok=True)
            self._initialize_audit()

    def _audit_connect(self) -> sqlite3.Connection:
        if self.audit_db_path is None:
            raise RuntimeError("audit database is not configured")
        db = sqlite3.connect(self.audit_db_path, timeout=10.0)
        db.execute("PRAGMA busy_timeout=10000")
        return db

    def _initialize_audit(self) -> None:
        with self._audit_connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS pd_gateway_invocations (
                    invocation_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    lease_id TEXT NOT NULL,
                    tool_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    input_sha256 TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    finished_at TEXT NOT NULL
                )
            """)

    def _authorize(
        self, *, task_id: str, agent_id: str, lease_id: str,
        tool_name: str, payload: Mapping[str, Any],
    ) -> tuple[dict[str, Any], ToolSpec, ToolHandler]:
        if not all(isinstance(v, str) and v.strip() for v in
                   (task_id, agent_id, lease_id, tool_name)):
            raise GatewayDenied("task, agent, lease and tool identities are required")
        registered = self.handlers.get(tool_name)
        if registered is None:
            raise GatewayDenied("tool is not registered")
        spec, handler = registered
        if not isinstance(payload, Mapping):
            raise GatewayDenied("tool input must be an object")
        if _json_size(payload) > spec.max_input_bytes:
            raise GatewayDenied("tool input exceeds configured size limit")

        contract = self.scheduler.get_contract(task_id)
        lease = self.scheduler.get_lease(lease_id)
        if contract is None or lease is None:
            raise GatewayDenied("task contract or lease not found")
        if contract.get("task_id") != task_id or lease.get("task_id") != task_id:
            raise GatewayDenied("task identity mismatch")
        if contract.get("assigned_agent_id") != agent_id or lease.get("agent_id") != agent_id:
            raise GatewayDenied("agent is not the assigned lease owner")
        if contract.get("lease_id") != lease_id or lease.get("lease_id") != lease_id:
            raise GatewayDenied("lease identity mismatch")
        if lease.get("status") != "active":
            raise GatewayDenied("lease is not active")
        if _parse_timestamp(lease["expires_at"]) <= self.now().astimezone(timezone.utc):
            raise GatewayDenied("lease has expired")

        try:
            role = Role(contract["role"])
        except (KeyError, ValueError, TypeError) as exc:
            raise GatewayDenied("contract role is invalid") from exc
        definition = ROLE_CATALOG[role]
        if role == Role.PROJECT_DIRECTOR:
            raise GatewayDenied("LLM agents cannot execute as Project Director")
        if tool_name not in definition.allowed_tools:
            raise GatewayDenied("tool is not allowed for the assigned role")
        if spec.write_scope:
            if spec.write_scope == "project_control_plane":
                raise GatewayDenied("control-plane writes are permanently denied")
            if spec.write_scope not in definition.write_scopes:
                raise GatewayDenied("write scope is not granted to the assigned role")
        return contract, spec, handler

    def resolve_workspace_path(self, relative_path: str) -> Path:
        """Resolve a workspace path and reject traversal, symlink escape and protected areas."""
        if not isinstance(relative_path, str) or not relative_path.strip():
            raise GatewayDenied("workspace path is required")
        candidate = Path(relative_path)
        if candidate.is_absolute():
            raise GatewayDenied("absolute paths are not accepted")
        if any(part in {"", ".", ".."} for part in candidate.parts):
            raise GatewayDenied("path traversal is not accepted")
        unresolved = self.workspace_root / candidate
        probe = self.workspace_root
        for part in candidate.parts:
            probe = probe / part
            if probe.is_symlink():
                raise GatewayDenied("symbolic links are not accepted in workspace paths")
        resolved = unresolved.resolve(strict=False)
        try:
            relative = resolved.relative_to(self.workspace_root)
        except ValueError as exc:
            raise GatewayDenied("path escapes the assigned workspace") from exc
        if any(part in PROTECTED_PARTS for part in relative.parts):
            raise GatewayDenied("protected workspace path")
        normalized = relative.as_posix()
        if any(normalized == prefix.rstrip("/") or normalized.startswith(prefix)
               for prefix in PROTECTED_PREFIXES):
            raise GatewayDenied("Project Director control-plane path is protected")
        return resolved

    def resolve_task_path(self, task_id: str, relative_path: str) -> Path:
        """Resolve a path only when it is covered by this task contract's scope.

        Scope entries are exact relative paths. A directory grant must end in '/'.
        This is a policy check; host handlers must still use OS-level isolation
        to eliminate filesystem TOCTOU races.
        """
        contract = self.scheduler.get_contract(task_id)
        if contract is None:
            raise GatewayDenied("task contract not found")
        resolved = self.resolve_workspace_path(relative_path)
        relative = resolved.relative_to(self.workspace_root).as_posix()
        scopes = contract.get("scope")
        if not isinstance(scopes, (list, tuple)) or not scopes:
            raise GatewayDenied("task has no valid write scope")
        allowed = False
        for raw_scope in scopes:
            if not isinstance(raw_scope, str) or not raw_scope.strip():
                continue
            scope = raw_scope.strip()
            if scope.startswith("/") or ".." in Path(scope).parts:
                continue
            if scope.endswith("/"):
                prefix = scope.rstrip("/")
                if relative == prefix or relative.startswith(prefix + "/"):
                    allowed = True
                    break
            elif relative == scope:
                allowed = True
                break
        if not allowed:
            raise GatewayDenied("path is outside the task's approved scope")
        return resolved

    def execute(
        self, *, task_id: str, agent_id: str, lease_id: str,
        tool_name: str, payload: Mapping[str, Any],
    ) -> ToolResult:
        contract, spec, handler = self._authorize(
            task_id=task_id, agent_id=agent_id, lease_id=lease_id,
            tool_name=tool_name, payload=payload,
        )
        invocation_id = str(uuid.uuid4())
        started = self.now().astimezone(timezone.utc).isoformat()
        input_digest = __import__("hashlib").sha256(
            json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        status = "succeeded"
        try:
            output = handler(dict(payload))
        except Exception:
            status = "failed"
            if self.audit_db_path:
                self._record(invocation_id, task_id, agent_id, contract, lease_id,
                             tool_name, status, input_digest, started)
            raise
        if self.audit_db_path:
            self._record(invocation_id, task_id, agent_id, contract, lease_id,
                         tool_name, status, input_digest, started)
        return ToolResult(invocation_id, tool_name, status, output)

    def _record(
        self, invocation_id: str, task_id: str, agent_id: str,
        contract: dict[str, Any], lease_id: str, tool_name: str, status: str,
        input_digest: str, started: str,
    ) -> None:
        finished = self.now().astimezone(timezone.utc).isoformat()
        with self._audit_connect() as db:
            db.execute(
                """INSERT INTO pd_gateway_invocations
                   (invocation_id,task_id,agent_id,role,lease_id,tool_name,status,
                    input_sha256,started_at,finished_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (invocation_id, task_id, agent_id, contract["role"], lease_id,
                 tool_name, status, input_digest, started, finished),
            )
