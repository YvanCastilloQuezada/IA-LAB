import tempfile
import unittest
from pathlib import Path

from engine.are_batch_budget import BatchBudget

IDENTITY = {
    "campaign_id": "ARE-EVAL-03",
    "battery_evaluation_id": "ARE-EVAL-02",
    "batch_id": "a1b2c3d4",
    "model": "gemma4",
    "model_id": "gemma-4-12b-it-qat-q4_0",
    "checkpoint_sha256": "b" * 64,
    "modality": "STANDARD",
    "battery_sha256": "a" * 64,
    "source_commit": "d" * 40,
}


class BatchBudgetTests(unittest.TestCase):
    def make_budget(self, folder, identity=None):
        return BatchBudget(Path(folder) / "budget.json", identity=identity or IDENTITY)

    def test_initial_budget_and_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            b = self.make_budget(tmp)
            self.assertEqual(b.remaining()["remaining_tokens"], 150000)
            self.assertEqual(b.remaining()["remaining_seconds"], 5000)
            self.assertEqual(b.summary()["identity"]["battery_evaluation_id"], "ARE-EVAL-02")

    def test_reservation_uses_global_balance_and_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            limits = self.make_budget(tmp).reserve("s1")
            self.assertEqual(limits["max_total_tokens"], 150000)
            self.assertEqual(limits["max_total_seconds"], 5000)
            self.assertEqual(limits["max_steps"], 120)
            self.assertEqual(limits["max_context_tokens"], 36864)
            self.assertEqual(limits["max_generation_tokens"], 5000)

    def test_active_reservation_blocks_second_session_after_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.make_budget(tmp).reserve("s1")
            resumed = self.make_budget(tmp)
            with self.assertRaisesRegex(RuntimeError, "BUDGET_RESERVATION_ALREADY_ACTIVE"):
                resumed.reserve("s2")

    def test_settlement_tracks_reported_and_estimated_separately(self):
        with tempfile.TemporaryDirectory() as tmp:
            b = self.make_budget(tmp)
            b.reserve("s1")
            result = b.settle("s1", elapsed_seconds=25, reported_tokens=800,
                              estimated_tokens=100, status="COMPLETED")
            self.assertEqual(result["remaining_tokens"], 149100)
            self.assertEqual(result["reported_tokens"], 800)
            self.assertEqual(result["estimated_tokens"], 100)
            self.assertFalse(result["overrun"])

    def test_token_overrun_is_recorded_and_blocks_next_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            b = self.make_budget(tmp)
            b.reserve("s1")
            result = b.settle("s1", elapsed_seconds=10, reported_tokens=150001,
                              estimated_tokens=0, status="COMPLETED")
            self.assertTrue(result["overrun"])
            self.assertEqual(result["token_overrun"], 1)
            self.assertEqual(result["status"], "EXCEEDED")
            with self.assertRaisesRegex(RuntimeError, "BATCH_BUDGET_OVERRUN_BLOCKED"):
                b.reserve("s2")

    def test_time_overrun_is_recorded(self):
        with tempfile.TemporaryDirectory() as tmp:
            b = self.make_budget(tmp)
            b.reserve("s1")
            result = b.settle("s1", elapsed_seconds=5001, reported_tokens=10,
                              estimated_tokens=0, status="COMPLETED")
            self.assertTrue(result["overrun"])
            self.assertEqual(result["time_overrun_seconds"], 1)

    def test_identity_mismatch_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.make_budget(tmp)
            changed = dict(IDENTITY, modality="THINKING")
            with self.assertRaisesRegex(RuntimeError, "BUDGET_IDENTITY_MISMATCH"):
                self.make_budget(tmp, changed)

    def test_invalid_battery_identity_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            changed = dict(IDENTITY, battery_evaluation_id="ARE-EVAL-03")
            with self.assertRaisesRegex(ValueError, "BUDGET_BATTERY_ID_INVALID"):
                self.make_budget(tmp, changed)

    def test_settled_session_cannot_be_counted_twice(self):
        with tempfile.TemporaryDirectory() as tmp:
            b = self.make_budget(tmp)
            b.reserve("s1")
            b.settle("s1", elapsed_seconds=10, reported_tokens=100,
                     estimated_tokens=0, status="COMPLETED")
            with self.assertRaisesRegex(RuntimeError, "BUDGET_SESSION_ALREADY_SETTLED"):
                b.reserve("s1")

    def test_unsettled_reservation_is_not_released(self):
        with tempfile.TemporaryDirectory() as tmp:
            b = self.make_budget(tmp)
            b.reserve("s1")
            resumed = self.make_budget(tmp)
            self.assertEqual(resumed.summary()["active_reservations"], ["s1"])

    def test_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "target.json"
            target.write_text("{}")
            (root / "budget.json").symlink_to(target)
            with self.assertRaisesRegex(RuntimeError, "BUDGET_FILE_IS_SYMLINK"):
                self.make_budget(tmp)


    def test_checkpoint_hash_is_required_and_validated(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = dict(IDENTITY)
            del missing["checkpoint_sha256"]
            with self.assertRaisesRegex(ValueError, "BUDGET_IDENTITY_SCHEMA_INVALID"):
                self.make_budget(tmp, missing)
        with tempfile.TemporaryDirectory() as tmp:
            invalid = dict(IDENTITY, checkpoint_sha256="z" * 64)
            with self.assertRaisesRegex(ValueError, "BUDGET_CHECKPOINT_SHA256_INVALID"):
                self.make_budget(tmp, invalid)

    def test_fractional_or_boolean_token_settlement_rejected(self):
        for bad in (1.5, True):
            with self.subTest(value=bad), tempfile.TemporaryDirectory() as tmp:
                budget = self.make_budget(tmp)
                budget.reserve("s1")
                with self.assertRaisesRegex(ValueError, "BUDGET_SETTLEMENT_VALUE_INVALID"):
                    budget.settle("s1", elapsed_seconds=1, reported_tokens=bad,
                                  estimated_tokens=0, status="COMPLETED")

    def test_noncanonical_limits_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "BUDGET_TOKEN_LIMIT_NOT_CANONICAL"):
                BatchBudget(Path(tmp) / "budget.json", identity=IDENTITY, max_tokens=60000)


if __name__ == "__main__":
    unittest.main()
