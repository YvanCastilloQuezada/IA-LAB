"""Deterministic team and resource policy for IA-LAB Project Director.

This module defines role contracts and resource eligibility. It does not launch
models or processes. Runtime execution must be performed by a separately
authorized adapter and must never weaken these policies.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import FrozenSet, Iterable, Optional
from uuid import uuid4


class Role(str, Enum):
    PROJECT_DIRECTOR = "project_director"
    PRODUCT_OWNER = "product_owner"
    SOFTWARE_ARCHITECT = "software_architect"
    UX_UI_DESIGNER = "ux_ui_designer"
    BACKEND_DEVELOPER = "backend_developer"
    FRONTEND_DEVELOPER = "frontend_developer"
    QA_REVIEWER = "qa_reviewer"
    SECURITY_ENGINEER = "security_engineer"
    DEVOPS_ENGINEER = "devops_engineer"
    SRE = "sre"
    DOCUMENTARIAN = "documentarian"
    RELEASE_MANAGER = "release_manager"
    MARKET_DOMAIN_ANALYST = "market_domain_analyst"


class WorkPhase(str, Enum):
    BOOTSTRAP = "bootstrap"
    DESIGN = "design"
    IMPLEMENTATION = "implementation"
    VERIFICATION = "verification"
    RELEASE = "release"
    OPERATIONS = "operations"
    MAINTENANCE = "maintenance"


class ResourceKind(str, Enum):
    GPU = "gpu"
    CPU = "cpu"


class TaskState(str, Enum):
    QUEUED = "queued"
    READY = "ready"
    ASSIGNED = "assigned"
    RUNNING = "running"
    SUBMITTED = "submitted"
    VERIFYING = "verifying"
    VERIFIED = "verified"
    ACCEPTED = "accepted"
    RELEASED = "released"
    REJECTED = "rejected"
    BLOCKED = "blocked"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class RoleDefinition:
    role: Role
    purpose: str
    capabilities: FrozenSet[str]
    allowed_tools: FrozenSet[str]
    write_scopes: FrozenSet[str]
    phases: FrozenSet[WorkPhase]
    continuous: bool = False
    independent_review_required: bool = False


ROLE_CATALOG: dict[Role, RoleDefinition] = {
    Role.PROJECT_DIRECTOR: RoleDefinition(
        Role.PROJECT_DIRECTOR, "Gobierna WBS, contratos, asignaciones, estados y evidencias.",
        frozenset({"plan", "assign", "coordinate", "verify_evidence", "recover"}),
        frozenset({"project_registry", "evidence_registry", "scheduler"}),
        frozenset({"project_control_plane"}), frozenset(WorkPhase), True, True),
    Role.PRODUCT_OWNER: RoleDefinition(
        Role.PRODUCT_OWNER, "Define valor, usuarios, alcance funcional y prioridades.",
        frozenset({"product_discovery", "requirements", "prioritization"}),
        frozenset({"read_project", "write_proposals"}),
        frozenset({"product_proposals"}), frozenset({WorkPhase.BOOTSTRAP, WorkPhase.DESIGN, WorkPhase.MAINTENANCE})),
    Role.SOFTWARE_ARCHITECT: RoleDefinition(
        Role.SOFTWARE_ARCHITECT, "Diseña arquitectura, módulos, contratos y restricciones.",
        frozenset({"architecture", "interfaces", "technical_decisions"}),
        frozenset({"read_project", "write_architecture_proposals"}),
        frozenset({"architecture_workspace"}), frozenset({WorkPhase.BOOTSTRAP, WorkPhase.DESIGN, WorkPhase.MAINTENANCE})),
    Role.UX_UI_DESIGNER: RoleDefinition(
        Role.UX_UI_DESIGNER, "Diseña experiencia, flujos, accesibilidad y especificaciones visuales.",
        frozenset({"ux_research", "interaction_design", "ui_specification"}),
        frozenset({"read_project", "write_design_specs"}),
        frozenset({"design_workspace"}), frozenset({WorkPhase.BOOTSTRAP, WorkPhase.DESIGN})),
    Role.BACKEND_DEVELOPER: RoleDefinition(
        Role.BACKEND_DEVELOPER, "Implementa APIs, lógica, datos y servicios.",
        frozenset({"backend_implementation", "tests"}),
        frozenset({"read_contract", "workspace_read", "workspace_write", "run_tests"}),
        frozenset({"backend_workspace"}), frozenset({WorkPhase.IMPLEMENTATION, WorkPhase.MAINTENANCE})),
    Role.FRONTEND_DEVELOPER: RoleDefinition(
        Role.FRONTEND_DEVELOPER, "Implementa interfaz e integración de cliente.",
        frozenset({"frontend_implementation", "ui_integration", "tests"}),
        frozenset({"read_contract", "workspace_read", "workspace_write", "run_tests"}),
        frozenset({"frontend_workspace"}), frozenset({WorkPhase.IMPLEMENTATION, WorkPhase.MAINTENANCE})),
    Role.QA_REVIEWER: RoleDefinition(
        Role.QA_REVIEWER, "Verifica entregables ajenos contra criterios y evidencia reproducible.",
        frozenset({"test_design", "regression", "independent_review"}),
        frozenset({"read_contract", "workspace_read", "run_tests", "read_evidence", "submit_review"}),
        frozenset(), frozenset({WorkPhase.VERIFICATION, WorkPhase.RELEASE, WorkPhase.MAINTENANCE}), False, True),
    Role.SECURITY_ENGINEER: RoleDefinition(
        Role.SECURITY_ENGINEER, "Revisa identidad, permisos, secretos, aislamiento y amenazas.",
        frozenset({"threat_model", "security_review", "policy_check"}),
        frozenset({"read_project", "security_scan", "submit_blocker"}),
        frozenset(), frozenset({WorkPhase.BOOTSTRAP, WorkPhase.DESIGN, WorkPhase.IMPLEMENTATION, WorkPhase.RELEASE})),
    Role.DEVOPS_ENGINEER: RoleDefinition(
        Role.DEVOPS_ENGINEER, "Prepara CI, builds, infraestructura y despliegues reproducibles.",
        frozenset({"ci_cd", "build", "deployment_preparation"}),
        frozenset({"read_contract", "workspace_read", "workspace_write", "run_build"}),
        frozenset({"deployment_workspace"}), frozenset({WorkPhase.IMPLEMENTATION, WorkPhase.RELEASE})),
    Role.SRE: RoleDefinition(
        Role.SRE, "Observa salud, capacidad, disponibilidad e incidentes.",
        frozenset({"monitoring", "incident_analysis", "capacity_planning"}),
        frozenset({"read_metrics", "read_logs", "create_incident"}),
        frozenset(), frozenset({WorkPhase.OPERATIONS, WorkPhase.IMPLEMENTATION, WorkPhase.MAINTENANCE}), True),
    Role.DOCUMENTARIAN: RoleDefinition(
        Role.DOCUMENTARIAN, "Documenta decisiones y resultados ya verificados.",
        frozenset({"documentation", "decision_recording"}),
        frozenset({"read_verified_evidence", "write_docs"}),
        frozenset({"documentation_workspace"}), frozenset(WorkPhase), True),
    Role.RELEASE_MANAGER: RoleDefinition(
        Role.RELEASE_MANAGER, "Prepara y controla el expediente de liberación.",
        frozenset({"release_readiness", "release_notes", "rollback_plan"}),
        frozenset({"read_evidence", "prepare_release"}),
        frozenset({"release_workspace"}), frozenset({WorkPhase.RELEASE}), False, True),
    Role.MARKET_DOMAIN_ANALYST: RoleDefinition(
        Role.MARKET_DOMAIN_ANALYST, "Analiza mercado, usuarios, competencia y dominio del problema.",
        frozenset({"market_research", "domain_analysis", "user_segments", "risk_analysis"}),
        frozenset({"read_project", "write_research_proposals"}),
        frozenset({"research_workspace"}), frozenset({WorkPhase.BOOTSTRAP, WorkPhase.DESIGN, WorkPhase.MAINTENANCE})),
}


@dataclass(frozen=True)
class ResourceProfile:
    resource_id: str
    kind: ResourceKind
    model_id: Optional[str]
    max_context_tokens: int
    max_concurrent_slots: int = 1
    available: bool = True
    capabilities: FrozenSet[str] = field(default_factory=frozenset)


@dataclass(frozen=True)
class RoleLease:
    lease_id: str
    role: Role
    resource_id: str
    model_id: Optional[str]
    task_id: str
    context_tokens: int
    issued_for_phase: WorkPhase


@dataclass(frozen=True)
class TaskContract:
    task_id: str
    role: Role
    objective: str
    scope: tuple[str, ...]
    constraints: tuple[str, ...]
    dependencies: tuple[str, ...]
    acceptance_criteria: tuple[str, ...]
    evidence_required: tuple[str, ...]
    phase: WorkPhase
    assigned_agent_id: str
    assigned_resource_id: str
    context_tokens: int
    lease_id: str
    contract_version: int = 1


class TeamPolicyError(ValueError):
    """Raised when a role, resource, or task transition violates governance."""


def default_resource_profiles() -> tuple[ResourceProfile, ...]:
    """Observed deployment profile; values are configurable, not hardware promises."""
    return (
        ResourceProfile("gpu-rtx-a400", ResourceKind.GPU, "gemma-4-e2b", 192_000, 1, True,
                        frozenset({"coordination", "long_context", "structured_output"})),
        ResourceProfile("gpu-rtx-3060", ResourceKind.GPU, "gemma-4-12b-coder", 64_000, 1, True,
                        frozenset({"code_generation", "code_analysis", "tests"})),
        ResourceProfile("cpu-ram", ResourceKind.CPU, None, 0, 1, True,
                        frozenset({"persistent_memory", "documentation", "monitoring"})),
    )


def choose_resource(
    role: Role,
    phase: WorkPhase,
    context_tokens: int,
    resources: Iterable[ResourceProfile],
) -> ResourceProfile:
    """Choose an eligible resource without combining GPU memory or assuming concurrency."""
    if context_tokens < 1:
        raise TeamPolicyError("context_tokens must be positive")
    definition = ROLE_CATALOG[role]
    if phase not in definition.phases:
        raise TeamPolicyError(f"{role.value} is not eligible during {phase.value}")

    candidates = [
        resource for resource in resources
        if resource.available and resource.max_concurrent_slots >= 1
        and context_tokens <= resource.max_context_tokens
    ]
    if not candidates:
        raise TeamPolicyError("No available resource satisfies the requested context")

    preferred = {
        Role.PROJECT_DIRECTOR: ("gpu-rtx-a400", "cpu-ram"),
        Role.SRE: ("cpu-ram",),
        Role.DOCUMENTARIAN: ("cpu-ram",),
        Role.BACKEND_DEVELOPER: ("gpu-rtx-3060", "cpu-ram"),
        Role.FRONTEND_DEVELOPER: ("gpu-rtx-3060", "cpu-ram"),
        Role.QA_REVIEWER: ("gpu-rtx-3060", "cpu-ram"),
        Role.SOFTWARE_ARCHITECT: ("gpu-rtx-3060", "gpu-rtx-a400", "cpu-ram"),
        Role.PRODUCT_OWNER: ("gpu-rtx-3060", "gpu-rtx-a400", "cpu-ram"),
        Role.UX_UI_DESIGNER: ("gpu-rtx-3060", "cpu-ram"),
        Role.SECURITY_ENGINEER: ("gpu-rtx-3060", "cpu-ram"),
        Role.DEVOPS_ENGINEER: ("cpu-ram", "gpu-rtx-3060"),
        Role.RELEASE_MANAGER: ("cpu-ram", "gpu-rtx-3060"),
        Role.MARKET_DOMAIN_ANALYST: ("gpu-rtx-a400", "gpu-rtx-3060", "cpu-ram"),
    }[role]
    rank = {resource_id: index for index, resource_id in enumerate(preferred)}
    return min(candidates, key=lambda item: (rank.get(item.resource_id, len(rank)), item.resource_id))


def issue_task_contract(
    *,
    task_id: str,
    role: Role,
    objective: str,
    scope: Iterable[str],
    constraints: Iterable[str],
    dependencies: Iterable[str],
    acceptance_criteria: Iterable[str],
    evidence_required: Iterable[str],
    phase: WorkPhase,
    agent_id: str,
    context_tokens: int,
    resources: Iterable[ResourceProfile],
) -> tuple[TaskContract, RoleLease]:
    """Create a bounded contract and lease; does not execute the agent."""
    required = {
        "task_id": task_id, "objective": objective, "agent_id": agent_id,
    }
    if any(not isinstance(value, str) or not value.strip() for value in required.values()):
        raise TeamPolicyError("task_id, objective and agent_id must be non-empty")
    scope_tuple = tuple(dict.fromkeys(scope))
    criteria_tuple = tuple(dict.fromkeys(acceptance_criteria))
    evidence_tuple = tuple(dict.fromkeys(evidence_required))
    if not scope_tuple or not criteria_tuple or not evidence_tuple:
        raise TeamPolicyError("scope, acceptance_criteria and evidence_required are mandatory")

    resource = choose_resource(role, phase, context_tokens, resources)
    lease = RoleLease(
        lease_id=str(uuid4()), role=role, resource_id=resource.resource_id,
        model_id=resource.model_id, task_id=task_id, context_tokens=context_tokens,
        issued_for_phase=phase,
    )
    contract = TaskContract(
        task_id=task_id, role=role, objective=objective.strip(), scope=scope_tuple,
        constraints=tuple(constraints), dependencies=tuple(dependencies),
        acceptance_criteria=criteria_tuple, evidence_required=evidence_tuple,
        phase=phase, assigned_agent_id=agent_id, assigned_resource_id=resource.resource_id,
        context_tokens=context_tokens, lease_id=lease.lease_id,
    )
    return contract, lease


_ALLOWED_TRANSITIONS: dict[TaskState, FrozenSet[TaskState]] = {
    TaskState.QUEUED: frozenset({TaskState.READY, TaskState.CANCELLED}),
    TaskState.READY: frozenset({TaskState.ASSIGNED, TaskState.BLOCKED, TaskState.CANCELLED}),
    TaskState.ASSIGNED: frozenset({TaskState.RUNNING, TaskState.CANCELLED, TaskState.FAILED}),
    TaskState.RUNNING: frozenset({TaskState.SUBMITTED, TaskState.BLOCKED, TaskState.FAILED, TaskState.CANCELLED}),
    TaskState.SUBMITTED: frozenset({TaskState.VERIFYING, TaskState.REJECTED}),
    TaskState.VERIFYING: frozenset({TaskState.VERIFIED, TaskState.REJECTED, TaskState.BLOCKED}),
    TaskState.VERIFIED: frozenset({TaskState.ACCEPTED, TaskState.REJECTED}),
    TaskState.ACCEPTED: frozenset({TaskState.RELEASED}),
    TaskState.REJECTED: frozenset({TaskState.READY, TaskState.CANCELLED}),
    TaskState.BLOCKED: frozenset({TaskState.READY, TaskState.CANCELLED, TaskState.FAILED}),
    TaskState.FAILED: frozenset({TaskState.READY, TaskState.CANCELLED}),
    TaskState.RELEASED: frozenset(),
    TaskState.CANCELLED: frozenset(),
}


def validate_transition(
    current: TaskState,
    target: TaskState,
    *,
    executor_agent_id: Optional[str] = None,
    reviewer_agent_id: Optional[str] = None,
    evidence_verified: bool = False,
    human_accepted: bool = False,
) -> None:
    """Enforce lifecycle boundaries; evidence hashes alone are not correctness."""
    if target not in _ALLOWED_TRANSITIONS[current]:
        raise TeamPolicyError(f"Invalid task transition: {current.value} -> {target.value}")
    if target == TaskState.VERIFIED:
        if not evidence_verified:
            raise TeamPolicyError("Verification requires independently verified evidence")
        if not reviewer_agent_id or reviewer_agent_id == executor_agent_id:
            raise TeamPolicyError("The reviewer must be identified and independent from the executor")
    if target == TaskState.ACCEPTED and not human_accepted:
        raise TeamPolicyError("Acceptance requires explicit owner approval")
