import json
import re
import tempfile
import unittest
from pathlib import Path

from engine.are_eval02_runner import (
    EXPECTED_DIMENSIONS, CAPABILITY_DIMENSIONS, EXPECTED_BATTERY_SHA256,
    ARTIFACTS, validate_battery, run_battery,
)

BATTERY = Path(__file__).resolve().parents[1] / "battery" / "ARE-EVALUACION-02-115-PREGUNTAS.json"


class AreEval02R2RunnerTests(unittest.TestCase):
    def test_battery_has_115_questions_and_0_to_10_rubric(self):
        data, digest = validate_battery(BATTERY)
        self.assertEqual(digest, EXPECTED_BATTERY_SHA256)
        self.assertEqual(len(data["questions"]), 115)
        self.assertEqual(data["total_points"], 1150)
        self.assertEqual([d["name"] for d in data["dimensions"]],
                         EXPECTED_DIMENSIONS + CAPABILITY_DIMENSIONS)
        self.assertTrue(all(q["max_score"] == 10 for q in data["questions"]))

    def _fake_agent(self, folder, calls, fail_once=None):
        failed_once = set()
        def fake(model, api, model_id, steps, seconds, tokens, context, task_prompt=None):
            calls.append(task_prompt)
            qid = re.search(r"QUESTION_ID: (ARE2-P\d{3})", task_prompt)
            if qid:
                qid = qid.group(1)
                filename = re.search(r"FILENAME: ([A-Za-z0-9_.-]+)", task_prompt).group(1)
                if fail_once and qid == fail_once and qid not in failed_once:
                    failed_once.add(qid)
                    raise RuntimeError("SIMULATED_INTERRUPTION")
                (folder / filename).write_text(
                    f"# {qid}\n\n**Respuesta:** respuesta demostrativa con contenido suficiente.\n"
                    "**Clasificación:** HECHO VERIFICADO.\n"
                    "**Evidencia:** referencia reproducible de prueba.\n",
                    encoding="utf-8"
                )
                return {"status": "COMPLETED", "session_id": f"session-{qid}-{calls.count(qid)}"}
            for name in re.findall(r"ARE2-[a-f0-9]{8}-[A-Za-z0-9_.-]+", task_prompt):
                path = folder / name
                if name.endswith(".json"):
                    path.write_text('{"evidence":[{"id":"e1","source":"test"}]}', encoding="utf-8")
                elif name.endswith(".jsonl"):
                    path.write_text('{"id":"e1","source":"test"}\n', encoding="utf-8")
                else:
                    path.write_text("# Síntesis\n\nSíntesis sustantiva con evidencia, límites y procedencia verificable.\n",
                                   encoding="utf-8")
            return {"status": "COMPLETED", "session_id": f"synthesis-{len(calls)}"}
        return fake

    def test_runs_115_individual_sessions_and_five_syntheses(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "mellum"
            folder.mkdir()
            calls = []
            result = run_battery(
                model="mellum", model_id="test-model", battery_path=BATTERY,
                results_root=root, model_folder=lambda m: folder,
                agent_run=self._fake_agent(folder, calls), batch_id="a1b2c3d4"
            )
            self.assertEqual(result["status"], "COMPLETED")
            self.assertEqual(result["questions_completed"], 115)
            self.assertEqual(result["syntheses_completed"], 5)
            self.assertEqual(len(calls), 120)
            checkpoint = json.loads((folder / "checkpoint.json").read_text())
            self.assertEqual(sum(x["status"] == "COMPLETED" for x in checkpoint["questions"].values()), 115)
            self.assertTrue(all(x["score"] is None for x in checkpoint["questions"].values()))

    def test_resume_does_not_repeat_completed_questions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "qwen"
            folder.mkdir()
            calls = []
            fail_id = "ARE2-P003"
            first = run_battery(
                model="qwen", model_id="test-model", battery_path=BATTERY,
                results_root=root, model_folder=lambda m: folder,
                agent_run=self._fake_agent(folder, calls, fail_once=fail_id),
                batch_id="b1b2b3b4"
            )
            self.assertEqual(first["status"], "INCOMPLETE")
            count_after_first = len(calls)
            second = run_battery(
                model="qwen", model_id="test-model", battery_path=BATTERY,
                results_root=root, model_folder=lambda m: folder,
                agent_run=self._fake_agent(folder, calls),
                batch_id="b1b2b3b4"
            )
            self.assertEqual(second["status"], "COMPLETED")
            # Exactly one question is retried; all 114 valid answers are skipped.
            self.assertEqual(len(calls) - count_after_first, 6)  # 1 question + 5 syntheses

    def test_checkpoint_identity_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "gemma"
            folder.mkdir()
            (folder / "checkpoint.json").write_text(json.dumps({
                "batch_id": "different", "battery_sha256": EXPECTED_BATTERY_SHA256,
                "model": "gemma", "source_commit": "d6051219996915ec49d426615058708777d7b2ce"
            }))
            with self.assertRaisesRegex(RuntimeError, "CHECKPOINT_IDENTITY_MISMATCH"):
                run_battery(
                    model="gemma", model_id="test", battery_path=BATTERY,
                    results_root=root, model_folder=lambda m: folder,
                    agent_run=lambda *a, **k: {"status": "COMPLETED"},
                    batch_id="c1c2c3c4"
                )

    def test_nonstandard_limits_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "mellum"
            folder.mkdir()
            with self.assertRaisesRegex(ValueError, "EVALUATION_LIMITS_MUST_MATCH_STANDARD_PROFILE"):
                run_battery(
                    model="mellum", model_id="test", battery_path=BATTERY,
                    results_root=folder.parent, model_folder=lambda m: folder,
                    agent_run=lambda *a, **k: {"status": "COMPLETED"},
                    max_total_seconds=3600, batch_id="d1d2d3d4"
                )


if __name__ == "__main__":
    unittest.main()
