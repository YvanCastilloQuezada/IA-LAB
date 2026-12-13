import unittest

from app.project_director_team import (
    Role, WorkPhase, ResourceKind, ResourceProfile, TaskState, TeamPolicyError,
    default_resource_profiles, choose_resource, issue_task_contract,
    validate_transition,
)


class ProjectDirectorTeamTests(unittest.TestCase):
    def setUp(self):
        self.resources = default_resource_profiles()

    def test_director_prefers_a400_for_long_context(self):
        selected = choose_resource(Role.PROJECT_DIRECTOR, WorkPhase.BOOTSTRAP, 150_000, self.resources)
        self.assertEqual(selected.resource_id, "gpu-rtx-a400")

    def test_code_role_uses_3060_for_64k_context(self):
        selected = choose_resource(Role.BACKEND_DEVELOPER, WorkPhase.IMPLEMENTATION, 60_000, self.resources)
        self.assertEqual(selected.resource_id, "gpu-rtx-3060")

    def test_cpu_fallback_requires_an_explicitly_measured_profile(self):
        measured_cpu = ResourceProfile(
            "cpu-ram", ResourceKind.CPU, "cpu-model-tested", 96_000, 1, True,
            frozenset({"code_generation"}),
        )
        selected = choose_resource(
            Role.BACKEND_DEVELOPER, WorkPhase.IMPLEMENTATION, 80_000,
            (*self.resources, measured_cpu),
        )
        self.assertEqual(selected.resource_id, "cpu-ram")

    def test_gpu_memory_is_not_combined(self):
        only_gpu = tuple(r for r in self.resources if r.kind == ResourceKind.GPU)
        with self.assertRaises(TeamPolicyError):
            choose_resource(Role.BACKEND_DEVELOPER, WorkPhase.IMPLEMENTATION, 250_000, only_gpu)

    def test_role_phase_is_enforced(self):
        with self.assertRaises(TeamPolicyError):
            choose_resource(Role.BACKEND_DEVELOPER, WorkPhase.BOOTSTRAP, 8_000, self.resources)

    def test_contract_requires_scope_criteria_and_evidence(self):
        with self.assertRaises(TeamPolicyError):
            issue_task_contract(
                task_id="WBS-1", role=Role.BACKEND_DEVELOPER, objective="Implement API",
                scope=[], constraints=[], dependencies=[], acceptance_criteria=["API responds"],
                evidence_required=["test log"], phase=WorkPhase.IMPLEMENTATION,
                agent_id="agent-backend-1", context_tokens=8000, resources=self.resources,
            )

    def test_contract_assigns_role_to_resource_without_launching_model(self):
        contract, lease = issue_task_contract(
            task_id="WBS-2", role=Role.BACKEND_DEVELOPER, objective="Implement API",
            scope=["server/app/api.py"], constraints=["No schema migration"],
            dependencies=[], acceptance_criteria=["API responds"],
            evidence_required=["pytest result", "git diff"], phase=WorkPhase.IMPLEMENTATION,
            agent_id="agent-backend-1", context_tokens=8000, resources=self.resources,
        )
        self.assertEqual(contract.assigned_resource_id, "gpu-rtx-3060")
        self.assertEqual(contract.lease_id, lease.lease_id)

    def test_executor_cannot_verify_own_work(self):
        with self.assertRaises(TeamPolicyError):
            validate_transition(
                TaskState.VERIFYING, TaskState.VERIFIED,
                executor_agent_id="agent-backend", reviewer_agent_id="agent-backend",
                evidence_verified=True,
            )

    def test_verified_requires_evidence(self):
        with self.assertRaises(TeamPolicyError):
            validate_transition(
                TaskState.VERIFYING, TaskState.VERIFIED,
                executor_agent_id="agent-backend", reviewer_agent_id="agent-qa",
                evidence_verified=False,
            )

    def test_acceptance_requires_human(self):
        with self.assertRaises(TeamPolicyError):
            validate_transition(TaskState.VERIFIED, TaskState.ACCEPTED, human_accepted=False)


if __name__ == "__main__":
    unittest.main()
