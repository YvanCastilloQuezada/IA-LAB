import re
import tempfile
import unittest
from pathlib import Path

from engine.are_eval02_runner import run_battery, EXPECTED_BATTERY_SHA256
from engine.are_batch_budget import BatchBudget

BATTERY = Path(__file__).resolve().parents[1] / "battery" / "ARE-EVALUACION-02-115-PREGUNTAS.json"
CHECKPOINT = "a" * 64


class FakeBudget:
    def __init__(self, modality="STANDARD"):
        self.active = []
        self.sessions = []
        self.modalities = []
        self.status = "READY"
        self.identity = {
            "campaign_id": "ARE-EVAL-03", "battery_evaluation_id": "ARE-EVAL-02",
            "batch_id": "a1b2c3d4", "model": "mellum", "model_id": "mellum-test",
            "checkpoint_sha256": CHECKPOINT, "modality": modality,
            "battery_sha256": EXPECTED_BATTERY_SHA256,
            "source_commit": "d6051219996915ec49d426615058708777d7b2ce",
        }

    def reserve(self, key):
        if self.active:
            raise RuntimeError("BUDGET_RESERVATION_ALREADY_ACTIVE")
        if any(x["session_key"] == key for x in self.sessions):
            raise RuntimeError("BUDGET_SESSION_ALREADY_SETTLED")
        self.active.append(key)
        self.status = "RUNNING"
        return {
            "max_total_tokens": 150000, "max_total_seconds": 5000,
            "max_steps": 120, "max_context_tokens": 36864,
            "max_generation_tokens": 5000,
        }

    def settle(self, key, **kwargs):
        if key not in self.active:
            raise RuntimeError("BUDGET_RESERVATION_NOT_FOUND")
        self.active.remove(key)
        self.sessions.append({"session_key": key, **kwargs})
        self.status = "READY"

    def summary(self):
        return {
            "active_reservations": list(self.active),
            "status": self.status,
            "settled_sessions": len(self.sessions),
        }


class AreEval03BudgetRunnerTests(unittest.TestCase):
    def _fake_agent(self, folder, budget, leave_pending=False):
        def fake(model, api, model_id, steps, seconds, tokens, context,
                 task_prompt=None, *, budget_controller=None,
                 budget_session_key=None, budget_limits=None, modality=None):
            self.assertEqual(budget_controller, budget)
            self.assertEqual(modality, budget.identity["modality"])
            budget.modalities.append(modality)
            self.assertEqual(budget_limits["max_steps"], 120)
            self.assertEqual(budget_limits["max_context_tokens"], 36864)
            self.assertEqual(budget_limits["max_generation_tokens"], 5000)
            qid = re.search(r"QUESTION_ID: (ARE2-P\d{3})", task_prompt)
            if qid:
                qid = qid.group(1)
                filename = re.search(r"FILENAME: ([A-Za-z0-9_.-]+)", task_prompt).group(1)
                (folder / filename).write_text(
                    f"# {qid}\n\n**Respuesta:** respuesta demostrativa con contenido suficiente.\n"
                    "**Clasificación:** HECHO VERIFICADO.\n"
                    "**Evidencia:** referencia reproducible de prueba.\n",
                    encoding="utf-8")
            else:
                for name in re.findall(r"ARE2-[a-f0-9]{8}-[A-Za-z0-9_.-]+", task_prompt):
                    path = folder / name
                    if name.endswith(".json"):
                        path.write_text('{"evidence":[{"id":"e1"}]}', encoding="utf-8")
                    elif name.endswith(".jsonl"):
                        path.write_text('{"id":"e1"}\n', encoding="utf-8")
                    else:
                        path.write_text("# Síntesis\n\nSíntesis sustantiva con evidencia y límites.\n",
                                       encoding="utf-8")
            if not leave_pending:
                budget_controller.settle(
                    budget_session_key, elapsed_seconds=1.0,
                    reported_tokens=10, estimated_tokens=0, status="COMPLETED")
            return {"status": "COMPLETED", "session_id": "fake-session"}
        return fake

    def _kwargs(self, folder, budget, agent, modality="STANDARD"):
        return dict(
            model="mellum", model_id="mellum-test",
            battery_path=BATTERY, results_root=folder.parent,
            model_folder=lambda _m: folder, agent_run=agent,
            batch_id="a1b2c3d4", budget_controller=budget,
            campaign_id="ARE-EVAL-03", checkpoint_sha256=CHECKPOINT,
            modality=modality,
        )

    def test_budgeted_batch_reserves_and_settles_all_120_sessions(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "mellum"
            folder.mkdir()
            budget = FakeBudget()
            result = run_battery(**self._kwargs(
                folder, budget, self._fake_agent(folder, budget)))
            self.assertEqual(result["status"], "COMPLETED")
            self.assertEqual(len(budget.sessions), 120)
            self.assertEqual(len(budget.modalities), 120)
            self.assertEqual(set(budget.modalities), {"STANDARD"})
            self.assertEqual(budget.active, [])
            self.assertEqual(result["questions_completed"], 115)
            self.assertEqual(result["syntheses_completed"], 5)


    def test_thinking_modality_reaches_all_120_runner_sessions(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "mellum"
            folder.mkdir()
            budget = FakeBudget("THINKING")
            result = run_battery(**self._kwargs(
                folder, budget, self._fake_agent(folder, budget),
                modality="THINKING"))
            self.assertEqual(result["status"], "COMPLETED")
            self.assertEqual(len(budget.sessions), 120)
            self.assertEqual(len(budget.modalities), 120)
            self.assertEqual(set(budget.modalities), {"THINKING"})
            self.assertEqual(budget.active, [])

    def test_real_batch_budget_ledger_integrates_with_120_runner_sessions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "mellum"
            folder.mkdir()
            identity = {
                "campaign_id": "ARE-EVAL-03",
                "battery_evaluation_id": "ARE-EVAL-02",
                "batch_id": "a1b2c3d4",
                "model": "mellum",
                "model_id": "mellum-test",
                "checkpoint_sha256": CHECKPOINT,
                "modality": "STANDARD",
                "battery_sha256": EXPECTED_BATTERY_SHA256,
                "source_commit": "d6051219996915ec49d426615058708777d7b2ce",
            }
            budget = BatchBudget(root / "budget.json", identity=identity)
            def fake(model, api, model_id, steps, seconds, tokens, context,
                     task_prompt=None, *, budget_controller=None,
                     budget_session_key=None, budget_limits=None, modality=None):
                qid = re.search(r"QUESTION_ID: (ARE2-P\d{3})", task_prompt)
                if qid:
                    qid = qid.group(1)
                    filename = re.search(r"FILENAME: ([A-Za-z0-9_.-]+)", task_prompt).group(1)
                    (folder / filename).write_text(
                        f"# {qid}\n\n**Respuesta:** respuesta demostrativa con contenido suficiente.\n"
                        "**Clasificación:** HECHO VERIFICADO.\n"
                        "**Evidencia:** referencia reproducible de prueba.\n",
                        encoding="utf-8")
                else:
                    for name in re.findall(r"ARE2-[a-f0-9]{8}-[A-Za-z0-9_.-]+", task_prompt):
                        path = folder / name
                        if name.endswith(".json"):
                            path.write_text('{"evidence":[{"id":"e1"}]}', encoding="utf-8")
                        elif name.endswith(".jsonl"):
                            path.write_text('{"id":"e1"}\n', encoding="utf-8")
                        else:
                            path.write_text("# Síntesis\n\nSíntesis sustantiva con evidencia y límites.\n",
                                           encoding="utf-8")
                budget_controller.settle(
                    budget_session_key, elapsed_seconds=1.0,
                    reported_tokens=10, estimated_tokens=0, status="COMPLETED")
                return {"status": "COMPLETED", "session_id": "real-ledger-test"}
            result = run_battery(
                model="mellum", model_id="mellum-test",
                battery_path=BATTERY, results_root=root,
                model_folder=lambda _m: folder, agent_run=fake,
                batch_id="a1b2c3d4", budget_controller=budget,
                campaign_id="ARE-EVAL-03", checkpoint_sha256=CHECKPOINT,
                modality="STANDARD",
            )
            summary = budget.summary()
            self.assertEqual(result["status"], "COMPLETED")
            self.assertEqual(summary["settled_sessions"], 120)
            self.assertEqual(summary["active_reservations"], [])
            self.assertEqual(summary["accounting"]["reported_tokens"], 1200)
            self.assertEqual(summary["accounting"]["estimated_tokens"], 0)
            self.assertEqual(summary["status"], "READY")


    def test_real_ledger_overrun_blocks_runner_after_first_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "mellum"
            folder.mkdir()
            identity = {
                "campaign_id": "ARE-EVAL-03",
                "battery_evaluation_id": "ARE-EVAL-02",
                "batch_id": "a1b2c3d4", "model": "mellum",
                "model_id": "mellum-test", "checkpoint_sha256": CHECKPOINT,
                "modality": "STANDARD", "battery_sha256": EXPECTED_BATTERY_SHA256,
                "source_commit": "d6051219996915ec49d426615058708777d7b2ce",
            }
            budget = BatchBudget(root / "budget.json", identity=identity)
            calls = []
            def overrun_agent(model, api, model_id, steps, seconds, tokens, context,
                              task_prompt=None, *, budget_controller=None,
                              budget_session_key=None, budget_limits=None, modality=None):
                calls.append(task_prompt)
                budget_controller.settle(
                    budget_session_key, elapsed_seconds=1.0,
                    reported_tokens=150001, estimated_tokens=0, status="COMPLETED")
                return {"status": "COMPLETED", "session_id": "overrun"}
            with self.assertRaisesRegex(RuntimeError, "BATCH_BUDGET_BLOCKED"):
                run_battery(
                    model="mellum", model_id="mellum-test",
                    battery_path=BATTERY, results_root=root,
                    model_folder=lambda _m: folder, agent_run=overrun_agent,
                    batch_id="a1b2c3d4", budget_controller=budget,
                    campaign_id="ARE-EVAL-03", checkpoint_sha256=CHECKPOINT,
                    modality="STANDARD",
                )
            self.assertEqual(len(calls), 1)
            self.assertEqual(budget.summary()["status"], "EXCEEDED")
            self.assertEqual(budget.summary()["active_reservations"], [])

    def test_pending_reservation_stops_runner_immediately(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "mellum"
            folder.mkdir()
            budget = FakeBudget()
            with self.assertRaisesRegex(RuntimeError, "BUDGET_RESERVATION_PENDING"):
                run_battery(**self._kwargs(
                    folder, budget, self._fake_agent(folder, budget, leave_pending=True)))
            self.assertEqual(len(budget.sessions), 0)
            self.assertEqual(budget.active, ["question:ARE2-P001:attempt:1"])

    def test_modality_identity_mismatch_rejected_on_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "mellum"
            folder.mkdir()
            budget = FakeBudget()
            run_battery(**self._kwargs(
                folder, budget, self._fake_agent(folder, budget)))
            budget.identity["modality"] = "THINKING"
            with self.assertRaisesRegex(RuntimeError, "CHECKPOINT_IDENTITY_MISMATCH"):
                run_battery(**self._kwargs(
                    folder, budget, self._fake_agent(folder, budget), modality="THINKING"))


if __name__ == "__main__":
    unittest.main()
