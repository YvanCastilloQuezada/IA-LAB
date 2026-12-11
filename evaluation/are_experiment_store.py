#!/usr/bin/env python3
"""SQLite persistence for ARE AI Research Harness.

SQLite is a structured index of experiment metadata. JSONL and report files
remain the chronological and documentary evidence records.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import stat
from contextlib import closing
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 2
DEFAULT_EXPERIMENT_ID = "are-eval-02-autonomous-recovery"


SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS models (
    model_key TEXT PRIMARY KEY,
    model_id TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS experiments (
    experiment_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    source_commit TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    experiment_id TEXT NOT NULL REFERENCES experiments(experiment_id),
    model_key TEXT NOT NULL REFERENCES models(model_key),
    model_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN (
        'RUNNING', 'COMPLETED', 'FAILED', 'INTERRUPTED',
        'TIME_LIMIT_REACHED', 'TOKEN_LIMIT_REACHED',
        'CONTEXT_LIMIT_REACHED', 'STEP_LIMIT_REACHED',
        'GENERATION_LENGTH_LIMIT_REACHED', 'FINAL_REPORT_NOT_SAVED', 'TOKEN_BUDGET_EXCEEDED'
    )),
    started_at TEXT NOT NULL,
    finished_at TEXT,
    source_commit TEXT NOT NULL,
    tracked_file_count INTEGER NOT NULL,
    limits_json TEXT NOT NULL,
    elapsed_seconds REAL,
    budget_tokens INTEGER NOT NULL DEFAULT 0,
    reported_tokens INTEGER NOT NULL DEFAULT 0,
    estimated_tokens INTEGER NOT NULL DEFAULT 0,
    tool_calls INTEGER NOT NULL DEFAULT 0,
    report_path TEXT,
    report_sha256 TEXT,
    error_type TEXT,
    error_message TEXT
);

CREATE INDEX IF NOT EXISTS idx_sessions_experiment_model
    ON sessions(experiment_id, model_key, started_at);

CREATE INDEX IF NOT EXISTS idx_sessions_status
    ON sessions(status, started_at);

CREATE TABLE IF NOT EXISTS events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL REFERENCES sessions(session_id),
    occurred_at TEXT NOT NULL,
    event_type TEXT NOT NULL,
    step INTEGER,
    metadata_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_events_session_time
    ON events(session_id, occurred_at, event_id);

CREATE TABLE IF NOT EXISTS tool_events (
    tool_event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL REFERENCES sessions(session_id),
    occurred_at TEXT NOT NULL,
    step INTEGER NOT NULL,
    tool_name TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('ok', 'error')),
    duration_seconds REAL NOT NULL,
    args_sha256 TEXT NOT NULL,
    output_sha256 TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tool_events_session
    ON tool_events(session_id, step, tool_event_id);

CREATE TABLE IF NOT EXISTS metrics (
    metric_id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL REFERENCES sessions(session_id),
    metric_name TEXT NOT NULL,
    numeric_value REAL NOT NULL,
    unit TEXT NOT NULL,
    provenance TEXT NOT NULL CHECK(provenance IN (
        'server_reported', 'harness_estimated', 'harness_measured', 'harness_derived'
    )),
    recorded_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_metrics_session
    ON metrics(session_id, metric_name);

CREATE TABLE IF NOT EXISTS findings (
    finding_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(session_id),
    claim TEXT NOT NULL,
    classification TEXT NOT NULL CHECK(classification IN (
        'verified', 'hypothesis', 'uncertainty'
    )),
    review_status TEXT NOT NULL DEFAULT 'pending' CHECK(review_status IN (
        'pending', 'verified', 'refuted', 'inconclusive'
    )),
    created_at TEXT NOT NULL,
    reviewed_at TEXT,
    reviewer_note TEXT
);

CREATE TABLE IF NOT EXISTS evidence (
    evidence_id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL REFERENCES sessions(session_id),
    finding_id TEXT REFERENCES findings(finding_id),
    evidence_kind TEXT NOT NULL,
    relative_path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    line_start INTEGER,
    line_end INTEGER,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_evidence_session
    ON evidence(session_id, evidence_kind);

CREATE TABLE IF NOT EXISTS evaluations (
    evaluation_id TEXT PRIMARY KEY,
    experiment_id TEXT NOT NULL REFERENCES experiments(experiment_id),
    model_key TEXT NOT NULL REFERENCES models(model_key),
    session_id TEXT NOT NULL REFERENCES sessions(session_id),
    criterion TEXT NOT NULL,
    score REAL,
    scale_min REAL,
    scale_max REAL,
    evaluator TEXT NOT NULL,
    rationale TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


class ExperimentStore:
    def __init__(self, database_path: str | Path, *, timeout: float = 10.0):
        self.path = Path(database_path).expanduser().absolute()
        self.timeout = float(timeout)
        if self.timeout <= 0:
            raise ValueError("SQLITE_TIMEOUT_MUST_BE_POSITIVE")

    @staticmethod
    def _open_safe_directory(path: Path) -> int:
        """Open/create every directory component without following symlinks."""
        if not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY"):
            raise RuntimeError("SQLITE_SAFE_DIRECTORY_FLAGS_UNAVAILABLE")

        absolute = Path(os.path.abspath(path))
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        fd = os.open("/", flags)

        try:
            for component in absolute.parts[1:]:
                try:
                    next_fd = os.open(component, flags, dir_fd=fd)
                except FileNotFoundError:
                    try:
                        os.mkdir(component, 0o700, dir_fd=fd)
                    except FileExistsError:
                        pass
                    next_fd = os.open(component, flags, dir_fd=fd)
                except OSError as exc:
                    # O_NOFOLLOW + O_DIRECTORY may report ENOTDIR for a
                    # symlink. Inspect the component without following it.
                    try:
                        info = os.stat(
                            component, dir_fd=fd, follow_symlinks=False
                        )
                    except OSError:
                        raise

                    if stat.S_ISLNK(info.st_mode):
                        raise RuntimeError(
                            "SQLITE_PARENT_IS_SYMLINK"
                        ) from exc

                    if not stat.S_ISDIR(info.st_mode):
                        raise RuntimeError(
                            "SQLITE_PARENT_NOT_DIRECTORY"
                        ) from exc

                    raise RuntimeError(
                        "SQLITE_PARENT_SAFE_OPEN_FAILED"
                    ) from exc

                os.close(fd)
                fd = next_fd

            if not stat.S_ISDIR(os.fstat(fd).st_mode):
                raise RuntimeError("SQLITE_PARENT_NOT_DIRECTORY")

            os.fchmod(fd, 0o700)
            return fd
        except Exception:
            os.close(fd)
            raise

    @staticmethod
    def _check_regular_path(path: Path, label: str) -> bool:
        """Reject symlinks and special files without following the final path."""
        try:
            info = path.lstat()
        except FileNotFoundError:
            return False

        if stat.S_ISLNK(info.st_mode):
            raise RuntimeError(f"SQLITE_{label}_IS_SYMLINK")

        if not stat.S_ISREG(info.st_mode):
            raise RuntimeError(f"SQLITE_{label}_NOT_REGULAR_FILE")

        return True

    @staticmethod
    def _restrict_file_permissions(path: Path, label: str) -> None:
        """Set exact 0600 permissions through a no-follow file descriptor."""
        flags = os.O_RDONLY | os.O_NOFOLLOW
        if hasattr(os, "O_NONBLOCK"):
            flags |= os.O_NONBLOCK

        try:
            fd = os.open(path, flags)
        except OSError as exc:
            raise RuntimeError(f"SQLITE_{label}_SAFE_OPEN_FAILED") from exc

        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise RuntimeError(f"SQLITE_{label}_NOT_REGULAR_FILE")
            os.fchmod(fd, 0o600)
        finally:
            os.close(fd)

    def _prepare_path(self) -> None:
        parent_fd = self._open_safe_directory(self.path.parent)
        os.close(parent_fd)

        self._check_regular_path(self.path, "DATABASE")
        self._check_regular_path(Path(str(self.path) + "-wal"), "WAL")
        self._check_regular_path(Path(str(self.path) + "-shm"), "SHM")

    def connect(self) -> sqlite3.Connection:
        self._prepare_path()

        con = sqlite3.connect(
            self.path, timeout=self.timeout, isolation_level=None
        )
        try:
            self._check_regular_path(self.path, "DATABASE")
            self._restrict_file_permissions(self.path, "DATABASE")

            con.row_factory = sqlite3.Row
            con.execute("PRAGMA foreign_keys=ON")
            con.execute(f"PRAGMA busy_timeout={int(self.timeout * 1000)}")

            mode = con.execute("PRAGMA journal_mode=WAL").fetchone()[0]
            if str(mode).lower() != "wal":
                raise RuntimeError(f"SQLITE_WAL_UNAVAILABLE:{mode}")

            # SQLite may create these files while enabling WAL.
            for suffix, label in (("-wal", "WAL"), ("-shm", "SHM")):
                sidecar = Path(str(self.path) + suffix)
                if self._check_regular_path(sidecar, label):
                    self._restrict_file_permissions(sidecar, label)

            con.execute("PRAGMA synchronous=FULL")
            con.execute("PRAGMA trusted_schema=OFF")
            self._migrate(con)
            return con
        except Exception:
            con.close()
            raise

    @staticmethod
    def _migrate(con: sqlite3.Connection) -> None:
        # La reconstrucción de sessions requiere desactivar FK fuera
        # de la transacción. Se verifica la integridad antes del COMMIT.
        con.execute("PRAGMA foreign_keys=OFF")
        try:
            con.execute("BEGIN IMMEDIATE")
            has_migrations = con.execute(
                "SELECT 1 FROM sqlite_master "
                "WHERE type='table' AND name='schema_migrations'"
            ).fetchone()

            current = 0
            if has_migrations:
                row = con.execute(
                    "SELECT COALESCE(MAX(version), 0) AS version "
                    "FROM schema_migrations"
                ).fetchone()
                current = int(row["version"])

            if current > SCHEMA_VERSION:
                raise RuntimeError("SQLITE_SCHEMA_NEWER_THAN_APPLICATION")

            if current == 0:
                statement = ""
                for line in SCHEMA.splitlines(keepends=True):
                    statement += line
                    if sqlite3.complete_statement(statement):
                        if statement.strip():
                            con.execute(statement)
                        statement = ""
                if statement.strip():
                    raise RuntimeError("SQLITE_SCHEMA_STATEMENT_INCOMPLETE")

                from datetime import datetime, timezone
                applied = datetime.now(timezone.utc).isoformat()
                con.execute(
                    "INSERT OR IGNORE INTO schema_migrations(version, applied_at) "
                    "VALUES (?, ?)",
                    (SCHEMA_VERSION, applied)
                )

            elif current == 1:
                row = con.execute(
                    "SELECT sql FROM sqlite_master "
                    "WHERE type='table' AND name='sessions'"
                ).fetchone()
                if not row or not row["sql"]:
                    raise RuntimeError("SQLITE_V1_SESSIONS_TABLE_MISSING")

                old_sql = row["sql"]
                new_sql = old_sql.replace(
                    "CREATE TABLE sessions",
                    "CREATE TABLE sessions_new",
                    1
                )
                old_status = "'FINAL_REPORT_NOT_SAVED'"
                if new_sql == old_sql or old_status not in new_sql:
                    raise RuntimeError("SQLITE_V1_SESSIONS_SCHEMA_UNEXPECTED")

                new_sql = new_sql.replace(
                    old_status,
                    "'FINAL_REPORT_NOT_SAVED', 'TOKEN_BUDGET_EXCEEDED'",
                    1
                )
                con.execute(new_sql)

                columns = [
                    item["name"]
                    for item in con.execute("PRAGMA table_info(sessions)")
                ]
                if not columns:
                    raise RuntimeError("SQLITE_V1_SESSIONS_COLUMNS_MISSING")

                quoted = ", ".join('"' + name.replace('"', '""') + '"' for name in columns)
                con.execute(
                    f"INSERT INTO sessions_new ({quoted}) "
                    f"SELECT {quoted} FROM sessions"
                )
                con.execute("DROP TABLE sessions")
                con.execute("ALTER TABLE sessions_new RENAME TO sessions")

                con.execute(
                    "CREATE INDEX IF NOT EXISTS idx_sessions_experiment_model "
                    "ON sessions(experiment_id, model_key, started_at)"
                )
                con.execute(
                    "CREATE INDEX IF NOT EXISTS idx_sessions_status "
                    "ON sessions(status, started_at)"
                )

                from datetime import datetime, timezone
                applied = datetime.now(timezone.utc).isoformat()
                con.execute(
                    "INSERT INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                    (2, applied)
                )

            violations = con.execute("PRAGMA foreign_key_check").fetchall()
            if violations:
                raise RuntimeError(
                    "SQLITE_FOREIGN_KEY_CHECK_FAILED: " + repr(violations[:10])
                )

            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.execute("PRAGMA foreign_keys=ON")

    def initialize(self) -> None:
        with closing(self.connect()) as con:
            pass

    def create_session(
        self, *, session_id: str, model_key: str, model_id: str,
        source_commit: str, tracked_file_count: int, limits: dict,
        started_at: str, experiment_id: str = DEFAULT_EXPERIMENT_ID,
        experiment_name: str = "ARE-EVAL-02 autonomous recovery"
    ) -> None:
        if not session_id or len(session_id) > 100:
            raise ValueError("INVALID_SESSION_ID")
        if model_key not in {"mellum", "qwen", "gemma"}:
            raise ValueError("INVALID_MODEL_KEY")
        if not model_id or len(model_id) > 200:
            raise ValueError("INVALID_MODEL_ID")
        with closing(self.connect()) as con:
            con.execute("BEGIN IMMEDIATE")
            try:
                # The harness uses a single-session process lock. A RUNNING row
                # from an earlier process is therefore an interrupted session.
                interrupted = con.execute(
                    "SELECT session_id FROM sessions WHERE status='RUNNING'"
                ).fetchall()
                con.execute(
                    """UPDATE sessions SET status='INTERRUPTED',
                       finished_at=?, error_type='PROCESS_INTERRUPTED',
                       error_message='A later session started before this session closed.'
                       WHERE status='RUNNING'""",
                    (started_at,)
                )
                for stale in interrupted:
                    con.execute(
                        """INSERT INTO events(
                           session_id, occurred_at, event_type, metadata_json
                           ) VALUES (?, ?, 'SESSION_INTERRUPTED', ?)""",
                        (stale["session_id"], started_at,
                         _json({"reason": "new_session_started"}))
                    )
                con.execute(
                    """INSERT INTO models(model_key, model_id, created_at)
                       VALUES (?, ?, ?)
                       ON CONFLICT(model_key) DO UPDATE SET model_id=excluded.model_id""",
                    (model_key, model_id, started_at)
                )
                con.execute(
                    """INSERT INTO experiments(experiment_id, name, source_commit, created_at)
                       VALUES (?, ?, ?, ?)
                       ON CONFLICT(experiment_id) DO UPDATE SET
                       source_commit=excluded.source_commit""",
                    (experiment_id, experiment_name, source_commit, started_at)
                )
                con.execute(
                    """INSERT INTO sessions(
                       session_id, experiment_id, model_key, model_id, status,
                       started_at, source_commit, tracked_file_count, limits_json
                       ) VALUES (?, ?, ?, ?, 'RUNNING', ?, ?, ?, ?)""",
                    (session_id, experiment_id, model_key, model_id, started_at,
                     source_commit, int(tracked_file_count), _json(limits))
                )
                con.commit()
            except Exception:
                con.rollback()
                raise

    def record_event(
        self, session_id: str, occurred_at: str, event_type: str,
        *, step: int | None = None, metadata: dict | None = None
    ) -> None:
        with closing(self.connect()) as con:
            con.execute(
                """INSERT INTO events(session_id, occurred_at, event_type, step, metadata_json)
                   VALUES (?, ?, ?, ?, ?)""",
                (session_id, occurred_at, event_type, step, _json(metadata or {}))
            )

    def record_tool_event(
        self, *, session_id: str, occurred_at: str, step: int,
        tool_name: str, status: str, duration_seconds: float,
        args: dict, output: Any
    ) -> None:
        if status not in {"ok", "error"}:
            raise ValueError("INVALID_TOOL_EVENT_STATUS")
        args_hash = hashlib.sha256(_json(args).encode("utf-8")).hexdigest()
        output_hash = hashlib.sha256(_json(output).encode("utf-8")).hexdigest()
        with closing(self.connect()) as con:
            con.execute(
                """INSERT INTO tool_events(
                   session_id, occurred_at, step, tool_name, status,
                   duration_seconds, args_sha256, output_sha256
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (session_id, occurred_at, int(step), tool_name, status,
                 float(duration_seconds), args_hash, output_hash)
            )

    def record_evidence(
        self, *, session_id: str, evidence_kind: str,
        relative_path: str, sha256: str, created_at: str,
        line_start: int | None = None, line_end: int | None = None
    ) -> int:
        """Register one immutable, hash-identified session artifact."""
        from pathlib import PurePosixPath

        if not isinstance(session_id, str) or not session_id.strip():
            raise ValueError("INVALID_EVIDENCE_SESSION_ID")
        if not isinstance(evidence_kind, str) or not evidence_kind.strip() or len(evidence_kind) > 80:
            raise ValueError("INVALID_EVIDENCE_KIND")
        if not isinstance(relative_path, str) or not relative_path or chr(92) in relative_path:
            raise ValueError("INVALID_EVIDENCE_PATH")

        parsed_path = PurePosixPath(relative_path)
        if parsed_path.is_absolute() or not parsed_path.parts or ".." in parsed_path.parts or str(parsed_path) != relative_path:
            raise ValueError("INVALID_EVIDENCE_PATH")

        if (
            not isinstance(sha256, str)
            or len(sha256) != 64
            or any(char not in "0123456789abcdef" for char in sha256)
        ):
            raise ValueError("INVALID_EVIDENCE_SHA256")

        if not isinstance(created_at, str) or not created_at.strip():
            raise ValueError("INVALID_EVIDENCE_TIMESTAMP")

        if line_start is not None and (
            not isinstance(line_start, int) or isinstance(line_start, bool) or line_start < 1
        ):
            raise ValueError("INVALID_EVIDENCE_LINE_START")
        if line_end is not None and (
            not isinstance(line_end, int) or isinstance(line_end, bool) or line_end < 1
        ):
            raise ValueError("INVALID_EVIDENCE_LINE_END")
        if line_start is not None and line_end is not None and line_end < line_start:
            raise ValueError("INVALID_EVIDENCE_LINE_RANGE")

        with closing(self.connect()) as con:
            con.execute("BEGIN IMMEDIATE")
            try:
                row = con.execute(
                    "SELECT status FROM sessions WHERE session_id=?",
                    (session_id,)
                ).fetchone()

                if row is None:
                    raise RuntimeError("EVIDENCE_SESSION_NOT_FOUND")
                if row["status"] != "RUNNING":
                    raise RuntimeError("EVIDENCE_SESSION_NOT_RUNNING")

                cur = con.execute(
                    """INSERT INTO evidence(
                       session_id, evidence_kind, relative_path, sha256,
                       line_start, line_end, created_at
                       ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (
                        session_id, evidence_kind, relative_path, sha256,
                        line_start, line_end, created_at
                    )
                )
                evidence_id = cur.lastrowid
                con.commit()
                return int(evidence_id)
            except Exception:
                con.rollback()
                raise

    def finish_session(
        self, *, session_id: str, finished_at: str, status: str,
        elapsed_seconds: float, budget_tokens: int, reported_tokens: int,
        estimated_tokens: int, tool_calls: int, report: dict | None = None,
        report_relative_path: str | None = None,
        error_type: str | None = None, error_message: str | None = None,
        register_final_evidence: bool = True
    ) -> None:
        allowed = {
            "COMPLETED", "FAILED", "INTERRUPTED", "TIME_LIMIT_REACHED", "TOKEN_LIMIT_REACHED",
            "CONTEXT_LIMIT_REACHED", "STEP_LIMIT_REACHED",
            "GENERATION_LENGTH_LIMIT_REACHED", "FINAL_REPORT_NOT_SAVED",
            "TOKEN_BUDGET_EXCEEDED",
        }
        if status not in allowed:
            raise ValueError("INVALID_FINAL_SESSION_STATUS")
        if not isinstance(register_final_evidence, bool):
            raise ValueError("INVALID_REGISTER_FINAL_EVIDENCE")
        report_path = (report.get("saved") or report.get("path")) if isinstance(report, dict) else None
        report_sha = report.get("sha256") if isinstance(report, dict) else None
        with closing(self.connect()) as con:
            con.execute("BEGIN IMMEDIATE")
            try:
                cur = con.execute(
                    """UPDATE sessions SET status=?, finished_at=?,
                       elapsed_seconds=?, budget_tokens=?, reported_tokens=?,
                       estimated_tokens=?, tool_calls=?, report_path=?,
                       report_sha256=?, error_type=?, error_message=?
                       WHERE session_id=? AND status='RUNNING'""",
                    (status, finished_at, float(elapsed_seconds), int(budget_tokens),
                     int(reported_tokens), int(estimated_tokens), int(tool_calls),
                     report_path, report_sha, error_type,
                     (error_message or "")[:4000] or None, session_id)
                )
                if cur.rowcount != 1:
                    raise RuntimeError("SQLITE_SESSION_NOT_RUNNING_OR_MISSING")
                metrics = [
                    ("elapsed_seconds", elapsed_seconds, "seconds", "harness_measured"),
                    ("budget_tokens", budget_tokens, "tokens", "harness_derived"),
                    ("reported_tokens", reported_tokens, "tokens", "server_reported"),
                    ("estimated_tokens", estimated_tokens, "tokens", "harness_estimated"),
                    ("tool_calls", tool_calls, "calls", "harness_measured"),
                ]
                for name, value, unit, provenance in metrics:
                    if value is not None:
                        con.execute(
                            """INSERT INTO metrics(
                               session_id, metric_name, numeric_value, unit,
                               provenance, recorded_at
                               ) VALUES (?, ?, ?, ?, ?, ?)""",
                            (session_id, name, float(value), unit, provenance, finished_at)
                        )
                if (
                    register_final_evidence
                    and report_path and report_sha and report_relative_path
                ):
                    con.execute(
                        """INSERT INTO evidence(
                           session_id, evidence_kind, relative_path, sha256, created_at
                           ) VALUES (?, 'final_report', ?, ?, ?)""",
                        (session_id, report_relative_path, report_sha, finished_at)
                    )
                con.execute(
                    """INSERT INTO events(session_id, occurred_at, event_type, metadata_json)
                       VALUES (?, ?, 'SESSION_FINISHED', ?)""",
                    (session_id, finished_at, _json({
                        "status": status, "elapsed_seconds": elapsed_seconds,
                        "tool_calls": tool_calls, "report_sha256": report_sha
                    }))
                )
                con.commit()
            except Exception:
                con.rollback()
                raise

    def session(self, session_id: str) -> dict | None:
        with closing(self.connect()) as con:
            row = con.execute(
                "SELECT * FROM sessions WHERE session_id=?", (session_id,)
            ).fetchone()
            return dict(row) if row else None
