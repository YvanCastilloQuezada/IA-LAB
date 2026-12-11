#!/usr/bin/env python3
"""Protocol and security smoke tests for ARE Research Harness V2.

Run on the ARE server:
  python3 /home/arki/ARE-AI-MODEL-LAB/research-harness/tests/test_are_harness_v2.py
"""
import importlib.util
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import tempfile
from contextlib import closing
import unittest
import sys
import urllib.error
from pathlib import Path
from unittest.mock import patch

ENGINE = Path(__file__).resolve().parents[1] / "engine" / "are_research_harness.py"
sys.path.insert(0, str(ENGINE.parent))
SPEC = importlib.util.spec_from_file_location("are_harness_v2_under_test", ENGINE)
H = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(H)


class FakeResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit=-1):
        return self.payload[:limit]


def response(message, tokens=10, finish_reason=None):
    if finish_reason is None:
        finish_reason = "tool_calls" if message.get("tool_calls") else "stop"
    return {
        "choices": [{
            "message": message,
            "finish_reason": finish_reason
        }],
        "usage": {"total_tokens": tokens}
    }


class HarnessV2Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="are-harness-test-")
        self.old_results = H.RESULTS
        H.RESULTS = Path(self.tmp.name) / "results"
        H._ACTIVE_SESSION = None

    def tearDown(self):
        H.RESULTS = self.old_results
        H._ACTIVE_SESSION = None
        self.tmp.cleanup()

    def test_sqlite_store_creates_wal_schema_and_restrictive_permissions(self):
        store = H._experiment_store()
        store.initialize()
        db = H.RESULTS / "are-experiments.sqlite3"
        self.assertTrue(db.is_file())
        self.assertEqual(db.stat().st_mode & 0o777, 0o600)
        with closing(store.connect()) as con:
            self.assertEqual(
                con.execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal"
            )
            tables = {
                row[0] for row in con.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
        self.assertTrue({
            "schema_migrations", "models", "experiments", "sessions",
            "events", "tool_events", "metrics", "findings",
            "evidence", "evaluations"
        }.issubset(tables))

    def test_sqlite_session_lifecycle_and_metric_provenance(self):
        store = H._experiment_store()
        store.create_session(
            session_id="session-test-1", model_key="qwen", model_id="qwen-test",
            source_commit="abc123", tracked_file_count=17,
            limits={"max_steps": 5}, started_at="2026-12-04T10:00:00+00:00"
        )
        store.record_event(
            "session-test-1", "2026-12-04T10:00:01+00:00",
            "ASSISTANT_MESSAGE", step=1, metadata={"finish_reason": "stop"}
        )
        store.finish_session(
            session_id="session-test-1",
            finished_at="2026-12-04T10:00:10+00:00",
            status="COMPLETED", elapsed_seconds=10.0, budget_tokens=120,
            reported_tokens=100, estimated_tokens=20, tool_calls=2
        )
        row = store.session("session-test-1")
        self.assertEqual(row["status"], "COMPLETED")
        self.assertEqual(row["experiment_id"], "are-eval-02-autonomous-recovery")
        with closing(store.connect()) as con:
            experiment = con.execute(
                "SELECT name FROM experiments WHERE experiment_id=?",
                ("are-eval-02-autonomous-recovery",)
            ).fetchone()
        self.assertEqual(experiment["name"], "ARE-EVAL-02 autonomous recovery")
        self.assertEqual(row["reported_tokens"], 100)
        self.assertEqual(row["estimated_tokens"], 20)
        with closing(store.connect()) as con:
            provenance = {
                row["metric_name"]: row["provenance"]
                for row in con.execute(
                    "SELECT metric_name, provenance FROM metrics"
                )
            }
        self.assertEqual(provenance["reported_tokens"], "server_reported")
        self.assertEqual(provenance["estimated_tokens"], "harness_estimated")

    def test_sqlite_new_session_marks_previous_running_session_interrupted(self):
        store = H._experiment_store()
        common = {
            "model_key": "mellum", "model_id": "mellum-test",
            "source_commit": "abc123", "tracked_file_count": 10,
            "limits": {}, "started_at": "2026-12-04T10:00:00+00:00"
        }
        store.create_session(session_id="session-old", **common)
        store.create_session(
            session_id="session-new",
            **{**common, "model_key": "gemma", "model_id": "gemma-test"}
        )
        self.assertEqual(store.session("session-old")["status"], "INTERRUPTED")
        self.assertEqual(store.session("session-new")["status"], "RUNNING")
        with closing(store.connect()) as con:
            event = con.execute(
                "SELECT event_type FROM events WHERE session_id='session-old'"
            ).fetchone()
        self.assertEqual(event["event_type"], "SESSION_INTERRUPTED")

    def test_sqlite_tool_event_stores_hashes_not_raw_payloads(self):
        store = H._experiment_store()
        store.create_session(
            session_id="session-tool", model_key="gemma", model_id="gemma-test",
            source_commit="abc123", tracked_file_count=1, limits={},
            started_at="2026-12-04T10:00:00+00:00"
        )
        store.record_tool_event(
            session_id="session-tool", occurred_at="2026-12-04T10:00:01+00:00",
            step=1, tool_name="read_file", status="ok", duration_seconds=0.2,
            args={"path": "client/src/App.tsx"},
            output={"content": "some source text"}
        )
        with closing(store.connect()) as con:
            row = con.execute("SELECT * FROM tool_events").fetchone()
        self.assertEqual(len(row["args_sha256"]), 64)
        self.assertEqual(len(row["output_sha256"]), 64)
        self.assertNotIn("some source text", str(dict(row)))

    def test_sqlite_rejects_symlink_database(self):
        with tempfile.TemporaryDirectory(prefix="are-db-link-") as tmp:
            root = Path(tmp)
            target = root / "target.sqlite3"
            target.touch()
            link = root / "linked.sqlite3"
            link.symlink_to(target)
            from are_experiment_store import ExperimentStore
            with self.assertRaisesRegex(RuntimeError, "IS_SYMLINK"):
                ExperimentStore(link).initialize()

    def test_sqlite_rejects_symlink_parent(self):
        from are_experiment_store import ExperimentStore

        with tempfile.TemporaryDirectory(prefix="are-db-parent-link-") as tmp:
            root = Path(tmp)
            outside = root / "outside"
            outside.mkdir()
            link = root / "linked-parent"
            link.symlink_to(outside, target_is_directory=True)

            with self.assertRaisesRegex(RuntimeError, "SQLITE_PARENT_IS_SYMLINK"):
                ExperimentStore(link / "database.sqlite3").initialize()

            self.assertFalse((outside / "database.sqlite3").exists())

    def test_sqlite_rejects_fifo_database(self):
        import os
        from are_experiment_store import ExperimentStore

        with tempfile.TemporaryDirectory(prefix="are-db-fifo-") as tmp:
            database = Path(tmp) / "database.sqlite3"
            os.mkfifo(database)

            with self.assertRaisesRegex(
                RuntimeError, "DATABASE_NOT_REGULAR_FILE"
            ):
                ExperimentStore(database).initialize()

    def test_sqlite_rejects_symlink_wal_sidecar(self):
        import sqlite3
        from are_experiment_store import ExperimentStore

        with tempfile.TemporaryDirectory(prefix="are-db-wal-link-") as tmp:
            root = Path(tmp)
            database = root / "database.sqlite3"
            outside = root / "outside-wal"
            outside.write_text("EXTERNAL_WAL_MUST_NOT_CHANGE", encoding="utf-8")

            store = ExperimentStore(database)
            store.initialize()

            sidecar = Path(str(database) + "-wal")
            sidecar.symlink_to(outside)

            with self.assertRaisesRegex(RuntimeError, "SQLITE_WAL_IS_SYMLINK"):
                store.connect()

            self.assertEqual(
                outside.read_text(encoding="utf-8"),
                "EXTERNAL_WAL_MUST_NOT_CHANGE"
            )

    def test_sqlite_rejects_symlink_shm_sidecar(self):
        import sqlite3
        from are_experiment_store import ExperimentStore

        with tempfile.TemporaryDirectory(prefix="are-db-shm-link-") as tmp:
            root = Path(tmp)
            database = root / "database.sqlite3"
            outside = root / "outside-shm"
            outside.write_text("EXTERNAL_SHM_MUST_NOT_CHANGE", encoding="utf-8")

            store = ExperimentStore(database)
            store.initialize()

            sidecar = Path(str(database) + "-shm")
            sidecar.symlink_to(outside)

            with self.assertRaisesRegex(RuntimeError, "SQLITE_SHM_IS_SYMLINK"):
                store.connect()

            self.assertEqual(
                outside.read_text(encoding="utf-8"),
                "EXTERNAL_SHM_MUST_NOT_CHANGE"
            )

    def test_sqlite_wal_and_shm_permissions_are_restrictive(self):
        import os
        from are_experiment_store import ExperimentStore

        with tempfile.TemporaryDirectory(prefix="are-db-sidecar-mode-") as tmp:
            database = Path(tmp) / "database.sqlite3"
            store = ExperimentStore(database)

            previous_umask = os.umask(0o022)
            con = None
            try:
                con = store.connect()
                con.execute("BEGIN IMMEDIATE")
                con.execute(
                    "INSERT INTO models(model_key, model_id, created_at) "
                    "VALUES (?, ?, ?)",
                    ("qwen", "test-model", "2026-12-04T00:00:00+00:00")
                )

                wal = Path(str(database) + "-wal")
                shm = Path(str(database) + "-shm")

                self.assertTrue(wal.exists(), "WAL sidecar was not created")
                self.assertTrue(shm.exists(), "SHM sidecar was not created")

                for path in (database, wal, shm):
                    mode = path.stat().st_mode & 0o777
                    self.assertEqual(
                        mode, 0o600,
                        f"Permissions must be exactly 0600: {path.name} mode={mode:o}"
                    )
            finally:
                if con is not None:
                    con.rollback()
                    con.close()
                os.umask(previous_umask)

    def test_sqlite_rejects_invalid_final_status(self):
        store = H._experiment_store()
        store.create_session(
            session_id="session-status", model_key="qwen", model_id="qwen-test",
            source_commit="abc123", tracked_file_count=1, limits={},
            started_at="2026-12-04T10:00:00+00:00"
        )
        with self.assertRaisesRegex(ValueError, "INVALID_FINAL_SESSION_STATUS"):
            store.finish_session(
                session_id="session-status", finished_at="now",
                status="SUCCESS", elapsed_seconds=1, budget_tokens=0,
                reported_tokens=0, estimated_tokens=0, tool_calls=0
            )

    def test_single_agent_session_lock(self):
        first = H._acquire_session_lock()
        try:
            with self.assertRaises(RuntimeError):
                H._acquire_session_lock()
        finally:
            H._release_session_lock(first)
        second = H._acquire_session_lock()
        H._release_session_lock(second)

    def test_redirects_are_blocked(self):
        request = H.urllib.request.Request("http://127.0.0.1:11800/v1")
        handler = H._NoRedirect()
        with self.assertRaises(urllib.error.HTTPError) as caught:
            handler.redirect_request(
                request, None, 302, "Found", {}, "http://example.com/"
            )
        caught.exception.close()

    def test_local_api_only(self):
        self.assertEqual(H._safe_api_base("http://127.0.0.1:11800/v1"),
                         "http://127.0.0.1:11800/v1")
        with self.assertRaises(ValueError):
            H._safe_api_base("https://example.com/v1")
        with self.assertRaises(ValueError):
            H._safe_api_base("http://192.168.1.20:11800/v1")

    def test_saved_report_verification_detects_tampering(self):
        saved = H.save_report("qwen", "tamper.md", "original")
        verified = H._verify_saved_report("qwen", saved)
        self.assertEqual(verified["sha256"], saved["sha256"])
        Path(saved["saved"]).write_text("modified")
        with self.assertRaises(RuntimeError):
            H._verify_saved_report("qwen", saved)

    def test_save_report_rejects_empty_and_whitespace_content(self):
        for content in ("", " ", "\n\t  "):
            with self.subTest(content=repr(content)):
                with self.assertRaises(ValueError):
                    H.save_report("qwen", "empty-report.md", content)

    def test_verify_saved_report_rejects_empty_content(self):
        folder = H._model_folder("qwen")
        target = folder / "empty-report.md"
        target.write_text(" \n\t", encoding="utf-8")
        report = {
            "saved": str(target),
            "sha256": H.file_sha(target)
        }
        with self.assertRaisesRegex(RuntimeError, "FINAL_REPORT_EMPTY"):
            H._verify_saved_report("qwen", report)

    def test_resolve_file_rejects_symlink_to_excluded_or_untracked_target(self):
        with tempfile.TemporaryDirectory(prefix="are-symlink-test-") as tmp:
            root = Path(tmp)

            excluded = root / "credentials.token"
            excluded.write_text("sensitive", encoding="utf-8")
            excluded_link = root / "public-link.ts"
            excluded_link.symlink_to(excluded.name)

            untracked = root / "untracked.ts"
            untracked.write_text("not tracked", encoding="utf-8")
            untracked_link = root / "another-public-link.ts"
            untracked_link.symlink_to(untracked.name)

            with patch.object(H, "ROOT", root):
                with self.assertRaises(ValueError):
                    H.resolve_file(
                        "public-link.ts",
                        {"public-link.ts", "credentials.token"}
                    )

                with self.assertRaises(ValueError):
                    H.resolve_file(
                        "another-public-link.ts",
                        {"another-public-link.ts"}
                    )

    def test_tool_argument_schema(self):
        self.assertEqual(
            H._validate_tool_arguments("read_file", {"path": "package.json"}),
            {"path": "package.json"}
        )
        for name, args in (
            ("read_file", {}),
            ("read_file", {"path": "package.json", "extra": True}),
            ("read_file", {"path": 42}),
            ("save_report", {"filename": "x.md", "content": "x",
                             "model": "qwen"}),
        ):
            with self.assertRaises((ValueError, TypeError)):
                H._validate_tool_arguments(name, args)

    def test_context_compaction_preserves_tool_call_pairs(self):
        messages = [
            {"role": "system", "content": "S" * 100},
            {"role": "user", "content": "U" * 100},
        ]
        for number in range(12):
            messages.append({
                "role": "assistant",
                "content": f"step {number}",
                "tool_calls": [{
                    "id": f"id-{number}",
                    "function": {"name": "list_files", "arguments": "{}"}
                }]
            })
            messages.append({
                "role": "tool",
                "tool_call_id": f"id-{number}",
                "content": ("evidence-" + str(number) + " ") * 150
            })
        compacted = H._compact_messages(messages, 4096)
        self.assertEqual(compacted[0]["role"], "system")
        self.assertEqual(compacted[1]["role"], "system")
        self.assertEqual(compacted[2]["role"], "user")
        # Every retained tool response must have its assistant call in the prompt.
        retained_ids = {
            call["id"]
            for item in compacted if item.get("role") == "assistant"
            for call in item.get("tool_calls", [])
        }
        for item in compacted:
            if item.get("role") == "tool":
                self.assertIn(item["tool_call_id"], retained_ids)

    def test_c51_active_prompt_preserves_chronological_position(self):
        system = {"role": "system", "content": "system"}
        previous = {"role": "user", "content": "previous task"}
        previous_result = {
            "role": "assistant",
            "content": "previous stage completed"
        }
        active = {"role": "user", "content": "ACTIVE C5.1 PROMPT"}
        assistant = {
            "role": "assistant",
            "content": "tool request",
            "tool_calls": [{
                "id": "call-1",
                "function": {"name": "list_files", "arguments": "{}"}
            }]
        }
        tool = {
            "role": "tool",
            "tool_call_id": "call-1",
            "content": "tool evidence"
        }
        messages = [
            system, previous, previous_result, active, assistant, tool
        ]

        compacted = H._compact_messages(
            messages, 8192, active_prompt=active, tools=[]
        )

        self.assertIs(compacted[0], system)
        self.assertIn(active, compacted)
        self.assertLess(compacted.index(previous_result), compacted.index(active))
        self.assertLess(compacted.index(active), compacted.index(assistant))
        self.assertLess(compacted.index(assistant), compacted.index(tool))

    def test_c51_compaction_drops_old_history_before_active_prompt(self):
        system = {"role": "system", "content": "system"}
        old = {"role": "user", "content": "OLD_EVIDENCE " * 500}
        active = {"role": "user", "content": "ACTIVE PROMPT"}
        assistant = {
            "role": "assistant",
            "content": "tool request",
            "tool_calls": [{
                "id": "call-keep",
                "function": {"name": "list_files", "arguments": "{}"}
            }]
        }
        tool = {
            "role": "tool",
            "tool_call_id": "call-keep",
            "content": "current evidence"
        }
        messages = [system, old, active, assistant, tool]

        compacted = H._compact_messages(
            messages, 500, active_prompt=active,
            tools=[], output_reserve=0
        )

        self.assertIs(compacted[0], system)
        self.assertIn(active, compacted)
        self.assertNotIn(old, compacted)
        self.assertLess(compacted.index(active), compacted.index(assistant))
        self.assertLess(compacted.index(assistant), compacted.index(tool))
        ledger = next(
            item for item in compacted
            if item.get("role") == "system" and item is not system
        )
        self.assertIn("OLD_EVIDENCE", ledger["content"])
        self.assertLess(compacted.index(ledger), compacted.index(active))

    def test_c51_compaction_drops_complete_post_prompt_tool_round(self):
        system = {"role": "system", "content": "system"}
        active = {"role": "user", "content": "ACTIVE PROMPT"}
        assistant = {
            "role": "assistant",
            "content": "large tool request",
            "tool_calls": [{
                "id": "call-drop",
                "function": {"name": "read_file", "arguments": "{}"}
            }]
        }
        tool = {
            "role": "tool",
            "tool_call_id": "call-drop",
            "content": "OLD_TOOL_EVIDENCE " * 500
        }
        latest = {"role": "assistant", "content": "latest response"}
        messages = [system, active, assistant, tool, latest]

        compacted = H._compact_messages(
            messages, 500, active_prompt=active,
            tools=[], output_reserve=0
        )

        self.assertIs(compacted[0], system)
        self.assertIn(active, compacted)
        self.assertNotIn(assistant, compacted)
        self.assertNotIn(tool, compacted)
        self.assertIn(latest, compacted)
        self.assertLess(compacted.index(active), compacted.index(latest))

        ledger = next(
            item for item in compacted
            if item.get("role") == "system" and item is not system
        )
        self.assertIn("OLD_TOOL_EVIDENCE", ledger["content"])
        self.assertLess(compacted.index(active), compacted.index(ledger))
        self.assertLess(compacted.index(ledger), compacted.index(latest))

    def test_token_estimator_includes_tool_schemas(self):
        messages = [{"role": "user", "content": "inspect repository"}]
        without_tools = H._estimate_tokens(messages)
        tools = [{
            "type": "function",
            "function": {
                "name": "large_tool",
                "description": "schema detail " * 500,
                "parameters": {"type": "object", "properties": {}}
            }
        }]
        with_tools = H._estimate_tokens(messages, tools=tools)
        self.assertGreater(with_tools, without_tools)

    def test_c51_compaction_rejects_unknown_active_prompt(self):
        messages = [
            {"role": "system", "content": "system"},
            {"role": "user", "content": "task"}
        ]
        with self.assertRaisesRegex(
            ValueError, "ACTIVE_PROMPT_NOT_IN_MESSAGES"
        ):
            H._compact_messages(
                messages,
                8192,
                active_prompt={"role": "user", "content": "not in history"},
                tools=[]
            )

    def test_results_root_rejects_symlink(self):
        with tempfile.TemporaryDirectory(prefix="are-results-link-") as tmp:
            base = Path(tmp)
            target = base / "outside"
            target.mkdir()
            link = base / "results"
            link.symlink_to(target, target_is_directory=True)

            with patch.object(H, "RESULTS", link):
                with self.assertRaises(OSError):
                    H._ensure_results_root()

    def test_model_folder_rejects_symlink(self):
        with tempfile.TemporaryDirectory(prefix="are-model-link-") as tmp:
            base = Path(tmp)
            results = base / "results"
            results.mkdir()
            outside = base / "outside"
            outside.mkdir()
            (results / "qwen").symlink_to(
                outside, target_is_directory=True
            )

            with patch.object(H, "RESULTS", results):
                with self.assertRaises(OSError):
                    H._model_folder("qwen")

    def test_jsonl_rejects_path_outside_results(self):
        with tempfile.TemporaryDirectory(prefix="are-jsonl-outside-") as tmp:
            base = Path(tmp)
            results = base / "results"
            outside = base / "outside"
            outside.mkdir()
            log = outside / "tool-audit.jsonl"

            with patch.object(H, "RESULTS", results):
                with self.assertRaisesRegex(
                    RuntimeError, "LOG_PATH_OUTSIDE_RESULTS"
                ):
                    H._append_jsonl(log, {"event": "must-not-write"})

            self.assertFalse(log.exists())

    def test_jsonl_rejects_symlink_target(self):
        with tempfile.TemporaryDirectory(prefix="are-jsonl-link-") as tmp:
            base = Path(tmp)
            results = base / "results"
            outside = base / "outside.jsonl"
            outside.write_text("untouched\n", encoding="utf-8")

            with patch.object(H, "RESULTS", results):
                folder = H._model_folder("qwen")
                link = folder / "tool-audit.jsonl"
                link.symlink_to(outside)

                with self.assertRaises(OSError):
                    H._append_jsonl(link, {"event": "must-not-write"})

            self.assertEqual(outside.read_text(encoding="utf-8"), "untouched\n")

    def test_jsonl_rejects_fifo_target(self):
        import os

        with tempfile.TemporaryDirectory(prefix="are-jsonl-fifo-") as tmp:
            results = Path(tmp) / "results"

            with patch.object(H, "RESULTS", results):
                folder = H._model_folder("qwen")
                fifo = folder / "tool-audit.jsonl"
                os.mkfifo(fifo)

                with self.assertRaises(OSError):
                    H._append_jsonl(fifo, {"event": "must-not-write"})

    def test_jsonl_valid_write_is_confined_and_private(self):
        with tempfile.TemporaryDirectory(prefix="are-jsonl-valid-") as tmp:
            results = Path(tmp) / "results"

            with patch.object(H, "RESULTS", results):
                folder = H._model_folder("qwen")
                log = folder / "tool-audit.jsonl"
                H._append_jsonl(log, {"event": "valid", "step": 1})

                self.assertEqual(
                    log.read_text(encoding="utf-8"),
                    '{"event": "valid", "step": 1}\n'
                )
                self.assertEqual(log.stat().st_mode & 0o777, 0o600)
                self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
                self.assertEqual(results.stat().st_mode & 0o777, 0o700)

    def test_report_verification_rejects_symlink(self):
        with tempfile.TemporaryDirectory(prefix="are-report-link-") as tmp:
            results = Path(tmp) / "results"
            outside = Path(tmp) / "outside.md"
            outside.write_text("external content", encoding="utf-8")

            with patch.object(H, "RESULTS", results):
                folder = H._model_folder("qwen")
                link = folder / "report.md"
                link.symlink_to(outside)
                report = {
                    "saved": str(link),
                    "sha256": H.file_sha(outside),
                }
                with self.assertRaisesRegex(RuntimeError, "FINAL_REPORT"):
                    H._verify_saved_report("qwen", report)

            self.assertEqual(
                outside.read_text(encoding="utf-8"), "external content"
            )

    def test_report_verification_rejects_path_outside_model(self):
        with tempfile.TemporaryDirectory(prefix="are-report-outside-") as tmp:
            results = Path(tmp) / "results"
            outside = Path(tmp) / "outside.md"
            outside.write_text("external content", encoding="utf-8")

            with patch.object(H, "RESULTS", results):
                H._model_folder("qwen")
                report = {
                    "saved": str(outside),
                    "sha256": H.file_sha(outside),
                }
                with self.assertRaisesRegex(
                    RuntimeError, "FINAL_REPORT_OUTSIDE_MODEL_DIRECTORY"
                ):
                    H._verify_saved_report("qwen", report)

    def test_report_verification_rejects_fifo(self):
        import os

        with tempfile.TemporaryDirectory(prefix="are-report-fifo-") as tmp:
            results = Path(tmp) / "results"

            with patch.object(H, "RESULTS", results):
                folder = H._model_folder("qwen")
                fifo = folder / "report.md"
                os.mkfifo(fifo)
                report = {"saved": str(fifo), "sha256": "0" * 64}

                with self.assertRaisesRegex(
                    RuntimeError, "FINAL_REPORT_NOT_REGULAR_FILE"
                ):
                    H._verify_saved_report("qwen", report)

    def test_save_report_does_not_overwrite_existing_file(self):
        with tempfile.TemporaryDirectory(prefix="are-report-overwrite-") as tmp:
            results = Path(tmp) / "results"

            with patch.object(H, "RESULTS", results):
                folder = H._model_folder("qwen")
                target = folder / "fixed.md"
                target.write_text("original", encoding="utf-8")

                with self.assertRaises(ValueError):
                    H.save_report("qwen", "fixed.md", "replacement")

                self.assertEqual(
                    target.read_text(encoding="utf-8"), "original"
                )

    def test_session_lock_rejects_symlink(self):
        with tempfile.TemporaryDirectory(prefix="are-lock-link-") as tmp:
            results = Path(tmp) / "results"
            results.mkdir()
            outside = Path(tmp) / "outside.lock"
            outside.write_text("untouched", encoding="utf-8")
            (results / ".agent-session.lock").symlink_to(outside)

            with patch.object(H, "RESULTS", results):
                with self.assertRaises(OSError):
                    H._acquire_session_lock()

            self.assertEqual(
                outside.read_text(encoding="utf-8"), "untouched"
            )

    def test_path_policy(self):
        self.assertFalse(H.allowed_path("../etc/passwd"))
        self.assertFalse(H.allowed_path(".env"))
        self.assertFalse(H.allowed_path("x/.arki-parti-backup-123/a.py"))
        self.assertTrue(H.allowed_path("client/src/App.tsx"))

    def test_tracked_inventory_excludes_backup_prefixes(self):
        from unittest.mock import patch
        with patch.object(H, "_git", return_value="src/main.py\0.arki-backup-x/old.py\0.arki-parti-backup-123/a.py\0"):
            files = H.tracked_files(refresh=True)
        prefixes = (
            ".arki-parti-backup-",
            ".arki-backups-",
            ".arki-backup-",
        )
        for rel in files:
            for part in Path(rel).parts:
                self.assertFalse(
                    part.lower().startswith(prefixes),
                    f"Backup presente en inventario: {rel}"
                )

    def test_compare_files_enforces_text_extension_policy(self):
        with tempfile.TemporaryDirectory(prefix="are-compare-policy-") as tmp:
            root = Path(tmp)
            a = root / "a.ts"
            b = root / "b.ts"
            db = root / "database.sqlite"

            a.write_text("const value = 1;\n", encoding="utf-8")
            b.write_text("const value = 2;\n", encoding="utf-8")
            db.write_bytes(b"SQLite binary test data")

            paths = {
                "a.ts": a,
                "b.ts": b,
                "database.sqlite": db,
            }

            with patch.object(
                H, "resolve_file", side_effect=lambda path: paths[path]
            ):
                result = H.compare_files("a.ts", "b.ts")
                self.assertIn("value", result["diff"])

                with self.assertRaisesRegex(
                    ValueError, "Tipo de archivo no permitido"
                ):
                    H.compare_files("database.sqlite", "a.ts")

                with self.assertRaisesRegex(
                    ValueError, "Tipo de archivo no permitido"
                ):
                    H.compare_files("database.sqlite", "database.sqlite")

    def test_read_and_dependencies_reject_oversized_files(self):
        with tempfile.TemporaryDirectory(prefix="are-read-limit-") as tmp:
            package = Path(tmp) / "package.json"
            package.write_text(
                " " * (H.MAX_READ_BYTES + 1),
                encoding="utf-8"
            )

            with patch.object(H, "resolve_file", return_value=package):
                with self.assertRaisesRegex(
                    ValueError, "demasiado grande"
                ):
                    H.read_file("package.json")

                with self.assertRaisesRegex(
                    ValueError, "demasiado grande"
                ):
                    H.inspect_dependencies("package.json")

    def test_mocked_agent_tool_call_and_final_report(self):
        first = response({
            "role": "assistant",
            "content": None,
            "tool_calls": [{
                "id": "call-1",
                "type": "function",
                "function": {
                    "name": "save_report",
                    "arguments": json.dumps({
                        "filename": "smoke-test.md",
                        "content": "# Mock report\n\nEvidence test."
                    })
                }
            }]
        })
        second = response({
            "role": "assistant",
            "content": "Informe guardado. Prueba de protocolo completada."
        })
        with patch.object(H, "verify_source_integrity",
                          return_value={"commit": "test", "git_status": "clean",
                                        "tracked_symlinks": "verified"}), \
             patch.object(H, "tracked_files", side_effect=lambda refresh=False: ["README.md"]), \
             patch.object(H, "_open_local_api",
                          side_effect=[FakeResponse(first), FakeResponse(second)]):
            result = H.agent_run(
                "qwen", "http://127.0.0.1:11800/v1", "mock-model", 3,
                60, 5000, 8192
            )
        self.assertEqual(result["status"], "COMPLETED")
        report = H.RESULTS / "qwen" / "smoke-test.md"
        self.assertTrue(report.is_file())
        self.assertEqual(report.read_text(), "# Mock report\n\nEvidence test.")
        self.assertEqual(report.stat().st_mode & 0o777, 0o600)

        store = H._experiment_store()
        session = store.session(result["session_id"])
        self.assertEqual(session["status"], "COMPLETED")
        self.assertEqual(session["model_key"], "qwen")
        self.assertEqual(session["report_sha256"], H.file_sha(report))
        with closing(store.connect()) as con:
            tool_rows = con.execute(
                "SELECT tool_name, status FROM tool_events WHERE session_id=?",
                (result["session_id"],)
            ).fetchall()
            evidence_rows = con.execute(
                "SELECT evidence_kind, sha256 FROM evidence WHERE session_id=?",
                (result["session_id"],)
            ).fetchall()
            event_types = {
                row[0] for row in con.execute(
                    "SELECT event_type FROM events WHERE session_id=?",
                    (result["session_id"],)
                )
            }
        self.assertEqual([(row["tool_name"], row["status"]) for row in tool_rows],
                         [("save_report", "ok")])
        self.assertEqual(evidence_rows[0]["evidence_kind"], "saved_report")
        self.assertEqual(evidence_rows[0]["sha256"], H.file_sha(report))
        self.assertIn("SESSION_STARTED", event_types)
        self.assertIn("SESSION_FINISHED", event_types)

    def _run_payload(self, payload, model="qwen"):
        with (
            patch.object(H, "verify_source_integrity",
                         return_value={"commit": "test", "git_status": "clean",
                                       "tracked_symlinks": "verified"}),
            patch.object(H, "tracked_files",
                         side_effect=lambda refresh=False: ["README.md"]),
            patch.object(H, "_open_local_api",
                         return_value=FakeResponse(payload))
        ):
            return H.agent_run(
                model, "http://127.0.0.1:11800/v1", "mock-model", 3,
                60, 5000, 8192
            )

    def test_token_budget_exceeded_discards_tool_calls_and_fails_closed(self):
        tool_response = response({
            "role": "assistant",
            "content": None,
            "tool_calls": [{
                "id": "over-budget-call",
                "type": "function",
                "function": {
                    "name": "list_files",
                    "arguments": "{}"
                }
            }]
        }, tokens=6000)

        with patch.object(H, "dispatch") as dispatch:
            result = self._run_payload(tool_response)

        self.assertEqual(result["status"], "TOKEN_BUDGET_EXCEEDED")
        self.assertEqual(result["reported_tokens"], 6000)
        self.assertEqual(result["estimated_tokens"], 0)
        self.assertEqual(result["estimated_or_reported_tokens"], 6000)
        self.assertEqual(result["tool_calls"], 0)
        dispatch.assert_not_called()

        store = H._experiment_store()
        session = store.session(result["session_id"])
        self.assertEqual(session["status"], "TOKEN_BUDGET_EXCEEDED")

        logs = list((H.RESULTS / "qwen").glob("session-*.jsonl"))
        self.assertEqual(len(logs), 1)
        events = [
            json.loads(line)
            for line in logs[0].read_text(encoding="utf-8").splitlines()
        ]
        budget_events = [
            event for event in events
            if event.get("event") == "TOKEN_BUDGET_EXCEEDED"
        ]
        self.assertEqual(len(budget_events), 1)
        self.assertEqual(budget_events[0]["budget_limit"], 5000)
        self.assertEqual(budget_events[0]["accumulated_tokens"], 6000)
        self.assertEqual(budget_events[0]["request_reported_tokens"], 6000)
        self.assertEqual(budget_events[0]["provenance"], "server_reported")
        self.assertEqual(budget_events[0]["tool_calls_discarded"], 1)

    def test_token_budget_exact_limit_is_not_overrun(self):
        final = response({
            "role": "assistant",
            "content": "Respuesta dentro del límite."
        }, tokens=5000)

        result = self._run_payload(final)

        self.assertEqual(result["status"], "FINAL_REPORT_NOT_SAVED")
        self.assertEqual(result["reported_tokens"], 5000)
        self.assertEqual(result["estimated_or_reported_tokens"], 5000)
        self.assertNotEqual(result["status"], "TOKEN_BUDGET_EXCEEDED")

    def test_token_budget_below_limit_is_not_overrun(self):
        final = response({
            "role": "assistant",
            "content": "Respuesta por debajo del límite."
        }, tokens=4999)

        result = self._run_payload(final)

        self.assertEqual(result["status"], "FINAL_REPORT_NOT_SAVED")
        self.assertEqual(result["reported_tokens"], 4999)
        self.assertEqual(result["estimated_or_reported_tokens"], 4999)
        self.assertNotEqual(result["status"], "TOKEN_BUDGET_EXCEEDED")

    def test_generation_length_is_incomplete_and_discards_partial_calls(self):
        partial = {
            "role": "assistant",
            "content": None,
            "tool_calls": [{
                "id": "partial-call",
                "type": "function",
                "function": {
                    "name": "list_files",
                    "arguments": "{}"
                }
            }]
        }
        result = self._run_payload(
            response(partial, finish_reason="length")
        )
        self.assertEqual(
            result["status"], "GENERATION_LENGTH_LIMIT_REACHED"
        )
        self.assertEqual(result["tool_calls"], 0)
        self.assertIsNone(result["report"])

    def test_rejects_missing_unknown_and_inconsistent_finish_reason(self):
        plain = {"role": "assistant", "content": "Respuesta de prueba."}
        with_calls = {
            "role": "assistant",
            "content": None,
            "tool_calls": [{
                "id": "call-invalid",
                "type": "function",
                "function": {"name": "list_files", "arguments": "{}"}
            }]
        }
        cases = [
            ("missing", {"choices": [{"message": plain}]}),
            ("unknown", response(plain, finish_reason="future_reason")),
            ("stop_with_calls", response(with_calls, finish_reason="stop")),
            ("tool_calls_without_calls",
             response(plain, finish_reason="tool_calls")),
        ]
        for label, payload in cases:
            with self.subTest(case=label):
                with self.assertRaises(RuntimeError):
                    self._run_payload(payload)

    def test_http_agent_rejects_empty_report_before_final_completion(self):
        first = response({
            "role": "assistant",
            "content": None,
            "tool_calls": [{
                "id": "call-empty-report",
                "type": "function",
                "function": {
                    "name": "save_report",
                    "arguments": json.dumps({
                        "filename": "empty-agent-report.md",
                        "content": " \n\t "
                    })
                }
            }]
        })

        second = response({
            "role": "assistant",
            "content": "La investigación ha concluido correctamente."
        })

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                request_body = json.loads(self.rfile.read(length))
                self.server.received.append(request_body)

                payload = self.server.responses.pop(0)
                encoded = json.dumps(payload).encode("utf-8")

                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(encoded)))
                self.end_headers()
                self.wfile.write(encoded)

            def log_message(self, format, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.responses = [first, second]
        server.received = []

        thread = threading.Thread(
            target=server.serve_forever,
            daemon=True
        )
        thread.start()

        try:
            with patch.object(
                H,
                "verify_source_integrity",
                return_value={
                    "commit": "test",
                    "git_status": "clean",
                    "tracked_symlinks": "verified"
                }
            ), patch.object(
                H,
                "tracked_files",
                side_effect=lambda refresh=False: ["README.md"]
            ):
                result = H.agent_run(
                    "qwen",
                    f"http://127.0.0.1:{server.server_port}/v1",
                    "mock-http-model",
                    3,
                    60,
                    5000,
                    8192
                )
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

        self.assertEqual(result["status"], "FINAL_REPORT_NOT_SAVED")
        self.assertIsNone(result["report"])
        self.assertEqual(result["tool_calls"], 1)

        self.assertEqual(len(server.received), 2)
        self.assertEqual(
            server.received[0]["tools"].__len__(),
            14
        )

        second_messages = server.received[1]["messages"]
        tool_results = [
            item for item in second_messages
            if item.get("role") == "tool"
        ]

        self.assertEqual(len(tool_results), 1)
        self.assertEqual(
            tool_results[0]["tool_call_id"],
            "call-empty-report"
        )

        tool_output = json.loads(tool_results[0]["content"])
        self.assertEqual(tool_output.get("error"), "ValueError")

        report_path = (
            H.RESULTS / "qwen" / "empty-agent-report.md"
        )
        self.assertFalse(report_path.exists())

    def test_agent_rejects_final_without_saved_report(self):
        final = response({"role": "assistant", "content": "No guardé informe."})
        with patch.object(H, "verify_source_integrity",
                          return_value={"commit": "test", "git_status": "clean",
                                        "tracked_symlinks": "verified"}), \
             patch.object(H, "tracked_files", side_effect=lambda refresh=False: ["README.md"]), \
             patch.object(H, "_open_local_api",
                          return_value=FakeResponse(final)):
            result = H.agent_run(
                "mellum", "http://127.0.0.1:11800/v1", "mock-model", 2,
                60, 5000, 8192
            )
        self.assertEqual(result["status"], "FINAL_REPORT_NOT_SAVED")


    def test_cli_returns_nonzero_for_incomplete_session(self):
        with patch.object(H.sys, "argv", [
            str(ENGINE), "agent", "--model", "qwen", "--model-id", "mock"
        ]), patch.object(H, "_acquire_session_lock", return_value=123), \
             patch.object(H, "_release_session_lock"), \
             patch.object(H, "agent_run", return_value={"status": "FINAL_REPORT_NOT_SAVED"}):
            self.assertEqual(H.main(), 2)

    def test_cli_returns_zero_only_for_completed_session(self):
        with patch.object(H.sys, "argv", [
            str(ENGINE), "agent", "--model", "qwen", "--model-id", "mock"
        ]), patch.object(H, "_acquire_session_lock", return_value=123), \
             patch.object(H, "_release_session_lock"), \
             patch.object(H, "agent_run", return_value={"status": "COMPLETED"}):
            self.assertEqual(H.main(), 0)

    def test_api_connection_failure_is_logged(self):
        with patch.object(H, "verify_source_integrity",
                          return_value={"commit": "test", "git_status": "clean",
                                        "tracked_symlinks": "verified"}), \
             patch.object(H, "tracked_files", side_effect=lambda refresh=False: ["README.md"]), \
             patch.object(H, "_open_local_api",
                          side_effect=urllib.error.URLError("mock offline")):
            with self.assertRaises(RuntimeError):
                H.agent_run(
                    "gemma", "http://127.0.0.1:11800/v1", "mock-model", 2,
                    60, 5000, 8192
                )
        logs = list((H.RESULTS / "gemma").glob("session-*.jsonl"))
        self.assertEqual(len(logs), 1)
        content = logs[0].read_text()
        self.assertIn("SESSION_ERROR", content)
        self.assertIn("SESSION_FINISHED", content)


    def test_git_tools_are_read_only_and_reconstruct_history(self):
        import subprocess
        with tempfile.TemporaryDirectory(prefix="are-git-tools-") as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", str(root)], check=True, capture_output=True)
            (root / "module.py").write_text("def alpha():\n    return 1\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(root), "add", "module.py"], check=True)
            subprocess.run(["git", "-C", str(root), "-c", "user.name=ARE Test", "-c", "user.email=are@example.invalid", "commit", "-m", "initial"], check=True, capture_output=True)
            first = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
            (root / "module.py").write_text("def alpha():\n    return 2\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(root), "add", "module.py"], check=True)
            subprocess.run(["git", "-C", str(root), "-c", "user.name=ARE Test", "-c", "user.email=are@example.invalid", "commit", "-m", "second"], check=True, capture_output=True)
            second = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
            old_root, old_commit = H.ROOT, H.COMMIT
            try:
                H.ROOT, H.COMMIT = root, second
                self.assertTrue(H.git_list_refs()["refs"])
                self.assertEqual(len(H.git_log(second, limit=5)["commits"]), 2)
                self.assertIn("second", H.git_show_commit(second)["show"])
                self.assertIn(first, H.git_file_history("module.py", second)["history"])
                self.assertIn("return 2", H.git_diff(first, second, "module.py")["diff"])
                self.assertIn("return 2", H.git_blame("module.py", second)["blame"])
                self.assertEqual(H._git(["status", "--porcelain"]), "")
            finally:
                H.ROOT, H.COMMIT = old_root, old_commit

    def test_git_show_commit_bounds_large_patch_output(self):
        import subprocess
        with tempfile.TemporaryDirectory(prefix="are-git-show-large-") as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", str(root)], check=True, capture_output=True)
            large_content = ("ARE-LARGE-COMMIT-CONTENT\n" * 20000)
            (root / "large.txt").write_text(large_content, encoding="utf-8")
            subprocess.run(["git", "-C", str(root), "add", "large.txt"], check=True)
            subprocess.run([
                "git", "-C", str(root), "-c", "user.name=ARE Test",
                "-c", "user.email=are@example.invalid", "commit", "-m",
                "large-output-regression"
            ], check=True, capture_output=True)
            commit = subprocess.check_output(
                ["git", "-C", str(root), "rev-parse", "HEAD"], text=True
            ).strip()
            old_root, old_commit = H.ROOT, H.COMMIT
            try:
                H.ROOT, H.COMMIT = root, commit
                result = H.git_show_commit(commit)
                self.assertIn("large-output-regression", result["show"])
                self.assertLess(len(result["show"]), 2000)
                self.assertNotIn("ARE-LARGE-COMMIT-CONTENT", result["show"])
            finally:
                H.ROOT, H.COMMIT = old_root, old_commit

    def test_git_tools_reject_option_injection_and_unsafe_paths(self):
        with self.assertRaises(ValueError):
            H._git_ref_or_commit("--help")
        with self.assertRaises(ValueError):
            H._git_path("../etc/passwd", H.COMMIT)
        with self.assertRaises(ValueError):
            H._git_path(":(glob)**", H.COMMIT)



    def test_c51_multiple_saved_reports_register_individual_evidence(self):
        first = response({
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "call-report-01",
                    "type": "function",
                    "function": {
                        "name": "save_report",
                        "arguments": json.dumps({
                            "filename": "dimension-part-01.md",
                            "content": "# Parte 1\n\nEvidencia de prueba uno."
                        })
                    }
                },
                {
                    "id": "call-report-02",
                    "type": "function",
                    "function": {
                        "name": "save_report",
                        "arguments": json.dumps({
                            "filename": "dimension-part-02.md",
                            "content": "# Parte 2\n\nEvidencia de prueba dos."
                        })
                    }
                }
            ]
        })
        second = response({
            "role": "assistant",
            "content": "Las dos partes fueron guardadas."
        })

        with (
            patch.object(
                H, "verify_source_integrity",
                return_value={
                    "commit": "test",
                    "git_status": "clean",
                    "tracked_symlinks": "verified"
                }
            ),
            patch.object(
                H, "tracked_files",
                side_effect=lambda refresh=False: ["README.md"]
            ),
            patch.object(
                H, "_open_local_api",
                side_effect=[FakeResponse(first), FakeResponse(second)]
            ) as api
        ):
            result = H.agent_run(
                "qwen", "http://127.0.0.1:11800/v1",
                "mock-model", 3, 60, 5000, 8192
            )

        self.assertEqual(result["status"], "COMPLETED")
        self.assertEqual(api.call_count, 2)
        self.assertEqual(result["tool_calls"], 2)

        expected = {
            "dimension-part-01.md": "# Parte 1\n\nEvidencia de prueba uno.",
            "dimension-part-02.md": "# Parte 2\n\nEvidencia de prueba dos."
        }
        expected_hashes = {}

        for filename, content in expected.items():
            path = H.RESULTS / "qwen" / filename
            self.assertTrue(path.is_file(), filename)
            self.assertEqual(path.read_text(encoding="utf-8"), content)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            expected_hashes[filename] = H.file_sha(path)

        store = H._experiment_store()
        session = store.session(result["session_id"])

        with closing(store.connect()) as con:
            evidence_rows = con.execute(
                """SELECT evidence_kind, relative_path, sha256
                   FROM evidence
                   WHERE session_id=?
                   ORDER BY evidence_id""",
                (result["session_id"],)
            ).fetchall()

            tool_rows = con.execute(
                """SELECT tool_name, status
                   FROM tool_events
                   WHERE session_id=?
                   ORDER BY rowid""",
                (result["session_id"],)
            ).fetchall()

        self.assertEqual(session["status"], "COMPLETED")
        self.assertEqual(len(evidence_rows), 2)
        self.assertEqual(
            [row["evidence_kind"] for row in evidence_rows],
            ["saved_report", "saved_report"]
        )

        actual_evidence = {
            Path(row["relative_path"]).name: row["sha256"]
            for row in evidence_rows
        }
        self.assertEqual(actual_evidence, expected_hashes)
        self.assertEqual(
            [(row["tool_name"], row["status"]) for row in tool_rows],
            [("save_report", "ok"), ("save_report", "ok")]
        )

        self.assertEqual(
            session["report_sha256"],
            expected_hashes["dimension-part-02.md"]
        )
        self.assertEqual(
            Path(session["report_path"]).name,
            "dimension-part-02.md"
        )
        self.assertEqual(len(result["saved_reports"]), 2)

    def test_c51_evidence_registration_failure_fails_session_closed(self):
        first = response({
            "role": "assistant",
            "content": None,
            "tool_calls": [{
                "id": "call-evidence-failure",
                "type": "function",
                "function": {
                    "name": "save_report",
                    "arguments": json.dumps({
                        "filename": "valid-but-unregistered.md",
                        "content": "# Informe válido\n\nContenido de prueba."
                    })
                }
            }]
        })

        with (
            patch.object(
                H, "verify_source_integrity",
                return_value={
                    "commit": "test",
                    "git_status": "clean",
                    "tracked_symlinks": "verified"
                }
            ),
            patch.object(
                H, "tracked_files",
                side_effect=lambda refresh=False: ["README.md"]
            ),
            patch.object(
                H, "_open_local_api",
                return_value=FakeResponse(first)
            ) as api,
            patch.object(
                H.ExperimentStore,
                "record_evidence",
                side_effect=RuntimeError("FORCED_EVIDENCE_DB_FAILURE")
            )
        ):
            result = H.agent_run(
                "qwen", "http://127.0.0.1:11800/v1",
                "mock-model", 3, 60, 5000, 8192
            )

        self.assertEqual(result["status"], "FAILED")
        self.assertEqual(result["tool_calls"], 1)
        self.assertEqual(api.call_count, 1)

        report = H.RESULTS / "qwen" / "valid-but-unregistered.md"
        self.assertTrue(report.is_file())
        self.assertEqual(
            report.read_text(encoding="utf-8"),
            "# Informe válido\n\nContenido de prueba."
        )

        store = H._experiment_store()
        session = store.session(result["session_id"])

        self.assertEqual(session["status"], "FAILED")
        self.assertEqual(
            session["error_type"],
            "EVIDENCE_REGISTRATION_FAILED"
        )

        with closing(store.connect()) as con:
            tool_rows = con.execute(
                """SELECT tool_name, status
                   FROM tool_events
                   WHERE session_id=?""",
                (result["session_id"],)
            ).fetchall()

            evidence_rows = con.execute(
                """SELECT evidence_id
                   FROM evidence
                   WHERE session_id=?""",
                (result["session_id"],)
            ).fetchall()

        self.assertEqual(len(tool_rows), 1)
        self.assertEqual(tool_rows[0]["tool_name"], "save_report")
        self.assertEqual(tool_rows[0]["status"], "error")
        self.assertEqual(len(evidence_rows), 0)

if __name__ == "__main__":
    unittest.main(verbosity=2)
