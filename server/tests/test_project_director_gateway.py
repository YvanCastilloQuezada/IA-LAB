from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.project_director_gateway import (
    GatewayDenied, ProjectDirectorGateway, ToolSpec,
)
from app.project_director_team import (
    Role, RoleLease, ResourceKind, ResourceProfile, TaskContract, WorkPhase,
)
from app.project_director_store import ProjectDirectorStore


def setup_gateway(tmp_path, role=Role.BACKEND_DEVELOPER, agent="agent-1"):
    resource = ResourceProfile("cpu-test", ResourceKind.CPU, None, 8192, 1, True)
    lease = RoleLease(
        "lease-1", role, resource.resource_id, None, "task-1", 2048,
        WorkPhase.IMPLEMENTATION,
    )
    contract = TaskContract(
        "task-1", role, "Implement isolated feature", ("server/app/example.py",),
        (), (), ("tests pass",), ("test report",), WorkPhase.IMPLEMENTATION,
        agent, resource.resource_id, 2048, lease.lease_id,
    )
    store = ProjectDirectorStore(tmp_path / "scheduler.sqlite3")
    store.acquire(contract, lease, resource, ttl_seconds=300)
    calls = []
    handlers = {
        "workspace_read": (ToolSpec("workspace_read"), lambda data: calls.append(data) or {"ok": True}),
        "workspace_write": (
            ToolSpec("workspace_write", write_scope="backend_workspace"),
            lambda data: calls.append(data) or {"written": True},
        ),
        "run_tests": (ToolSpec("run_tests"), lambda data: {"passed": True}),
    }
    root = tmp_path / "workspace"
    root.mkdir()
    gateway = ProjectDirectorGateway(
        scheduler=store, workspace_root=root, handlers=handlers,
        audit_db_path=tmp_path / "audit.sqlite3",
    )
    return gateway, calls, root, lease


def test_registered_role_tool_executes_and_is_audited(tmp_path):
    gateway, calls, _, lease = setup_gateway(tmp_path)
    result = gateway.execute(
        task_id="task-1", agent_id="agent-1", lease_id=lease.lease_id,
        tool_name="workspace_write", payload={"path": "src/example.py"},
    )
    assert result.status == "succeeded"
    assert calls == [{"path": "src/example.py"}]
    import sqlite3
    with sqlite3.connect(tmp_path / "audit.sqlite3") as db:
        assert db.execute("SELECT COUNT(*) FROM pd_gateway_invocations").fetchone()[0] == 1


def test_unknown_tool_is_denied(tmp_path):
    gateway, calls, _, lease = setup_gateway(tmp_path)
    with pytest.raises(GatewayDenied, match="not registered"):
        gateway.execute(task_id="task-1", agent_id="agent-1", lease_id=lease.lease_id,
                        tool_name="shell", payload={"command": "whoami"})
    assert calls == []


def test_agent_identity_and_lease_owner_are_enforced(tmp_path):
    gateway, calls, _, lease = setup_gateway(tmp_path)
    with pytest.raises(GatewayDenied, match="assigned lease owner"):
        gateway.execute(task_id="task-1", agent_id="intruder", lease_id=lease.lease_id,
                        tool_name="workspace_read", payload={})
    assert calls == []


def test_role_tool_allowlist_is_enforced(tmp_path):
    gateway, calls, _, lease = setup_gateway(tmp_path, role=Role.QA_REVIEWER)
    with pytest.raises(GatewayDenied, match="not allowed"):
        gateway.execute(task_id="task-1", agent_id="agent-1", lease_id=lease.lease_id,
                        tool_name="workspace_write", payload={})
    assert calls == []


def test_expired_lease_is_denied(tmp_path):
    gateway, calls, _, lease = setup_gateway(tmp_path)
    gateway.now = lambda: datetime.now(timezone.utc) + timedelta(days=1)
    with pytest.raises(GatewayDenied, match="expired"):
        gateway.execute(task_id="task-1", agent_id="agent-1", lease_id=lease.lease_id,
                        tool_name="workspace_read", payload={})
    assert calls == []


def test_control_plane_role_cannot_be_used_by_agent(tmp_path):
    gateway, calls, _, lease = setup_gateway(tmp_path, role=Role.PROJECT_DIRECTOR)
    with pytest.raises(GatewayDenied, match="cannot execute as Project Director"):
        gateway.execute(task_id="task-1", agent_id="agent-1", lease_id=lease.lease_id,
                        tool_name="workspace_read", payload={})
    assert calls == []


@pytest.mark.parametrize("path", [
    "../outside.txt", "/etc/passwd", "server/app/project_director_team.py",
    ".git/config", ".env",
])
def test_workspace_path_policy_rejects_escape_and_protected_paths(tmp_path, path):
    gateway, _, _, _ = setup_gateway(tmp_path)
    with pytest.raises(GatewayDenied):
        gateway.resolve_workspace_path(path)


def test_workspace_path_allows_scoped_relative_path(tmp_path):
    gateway, _, root, _ = setup_gateway(tmp_path)
    resolved = gateway.resolve_workspace_path("src/module.py")
    assert resolved == root / "src" / "module.py"


def test_task_path_must_match_exact_contract_scope(tmp_path):
    gateway, _, root, _ = setup_gateway(tmp_path)
    allowed = gateway.resolve_task_path("task-1", "server/app/example.py")
    assert allowed == root / "server" / "app" / "example.py"

    with pytest.raises(GatewayDenied, match="outside the task"):
        gateway.resolve_task_path("task-1", "server/app/other.py")


def test_task_directory_scope_allows_descendants_only(tmp_path):
    gateway, _, root, _ = setup_gateway(tmp_path)
    contract = gateway.scheduler.get_contract("task-1")
    contract["scope"] = ["src/"]
    gateway.scheduler.get_contract = lambda task_id: contract

    assert gateway.resolve_task_path("task-1", "src/module/file.py") == root / "src/module/file.py"
    with pytest.raises(GatewayDenied, match="outside the task"):
        gateway.resolve_task_path("task-1", "src-other/file.py")


def test_task_path_rejects_symlink_even_when_target_is_inside_workspace(tmp_path):
    gateway, _, root, _ = setup_gateway(tmp_path)
    (root / "real").mkdir()
    (root / "alias").symlink_to(root / "real", target_is_directory=True)
    with pytest.raises(GatewayDenied, match="symbolic links"):
        gateway.resolve_task_path("task-1", "alias/file.py")


def test_oversized_payload_is_denied_before_handler(tmp_path):
    gateway, calls, _, lease = setup_gateway(tmp_path)
    gateway.handlers["workspace_read"] = (
        ToolSpec("workspace_read", max_input_bytes=8), lambda data: calls.append(data)
    )
    with pytest.raises(GatewayDenied, match="exceeds"):
        gateway.execute(task_id="task-1", agent_id="agent-1", lease_id=lease.lease_id,
                        tool_name="workspace_read", payload={"large": "x" * 100})
    assert calls == []
