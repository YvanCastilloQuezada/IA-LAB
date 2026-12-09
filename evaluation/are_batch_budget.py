#!/usr/bin/env python3
"""Persistent, locked and fail-closed budget ledger for ARE campaigns."""

import datetime
import fcntl
import hashlib
import json
import math
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

DEFAULT_MAX_TOKENS = 150_000
DEFAULT_MAX_SECONDS = 5_000


def _utc_now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _atomic_write(path, payload):
    path = Path(path)
    if path.is_symlink():
        raise RuntimeError("BUDGET_FILE_IS_SYMLINK")

    fd, temp_name = tempfile.mkstemp(
        prefix=".budget-", suffix=".tmp", dir=path.parent
    )
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, path)
        dir_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


class BatchBudget:
    """One budget ledger per exact campaign/model/checkpoint/modality."""

    def __init__(
        self, path, *, identity,
        max_tokens=DEFAULT_MAX_TOKENS,
        max_seconds=DEFAULT_MAX_SECONDS,
    ):
        self.path = Path(path)
        self.lock_path = self.path.with_name(self.path.name + ".lock")
        self.identity = dict(identity)
        self.max_tokens = int(max_tokens)
        self.max_seconds = int(max_seconds)

        if self.max_tokens != DEFAULT_MAX_TOKENS:
            raise ValueError("BUDGET_TOKEN_LIMIT_NOT_CANONICAL")
        if self.max_seconds != DEFAULT_MAX_SECONDS:
            raise ValueError("BUDGET_TIME_LIMIT_NOT_CANONICAL")

        required = {
            "campaign_id", "battery_evaluation_id", "batch_id",
            "model", "model_id", "checkpoint_sha256", "modality",
            "battery_sha256", "source_commit",
        }
        if set(self.identity) != required:
            raise ValueError("BUDGET_IDENTITY_SCHEMA_INVALID")
        if self.identity["campaign_id"] != "ARE-EVAL-03":
            raise ValueError("BUDGET_CAMPAIGN_ID_INVALID")
        if self.identity["battery_evaluation_id"] != "ARE-EVAL-02":
            raise ValueError("BUDGET_BATTERY_ID_INVALID")
        if self.identity["modality"] not in {"STANDARD", "THINKING"}:
            raise ValueError("BUDGET_MODALITY_INVALID")
        for field in ("battery_sha256", "checkpoint_sha256"):
            value = self.identity[field]
            if not isinstance(value, str) or not __import__("re").fullmatch(r"[a-f0-9]{64}", value):
                raise ValueError(f"BUDGET_{field.upper()}_INVALID")
        if not isinstance(self.identity["source_commit"], str) or not __import__("re").fullmatch(r"[a-f0-9]{40}", self.identity["source_commit"]):
            raise ValueError("BUDGET_SOURCE_COMMIT_INVALID")
        for field in ("campaign_id", "battery_evaluation_id", "batch_id", "model", "model_id"):
            if not isinstance(self.identity[field], str) or not self.identity[field].strip():
                raise ValueError(f"BUDGET_{field.upper()}_INVALID")

        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.path.is_symlink() or self.lock_path.is_symlink():
            raise RuntimeError("BUDGET_FILE_IS_SYMLINK")

        with self._locked():
            if not self.path.exists():
                self.state = self._new_state()
                self._save()
            else:
                self._load()

    def _new_state(self):
        return {
            "schema_version": 2,
            "identity": self.identity,
            "limits": {
                "max_tokens": self.max_tokens,
                "max_seconds": self.max_seconds,
            },
            "spent": {
                "reported_tokens": 0,
                "estimated_tokens": 0,
                "elapsed_seconds": 0.0,
            },
            "reservations": {},
            "sessions": [],
            "overruns": [],
            "status": "READY",
            "created_at": _utc_now(),
            "updated_at": _utc_now(),
        }

    @contextmanager
    def _locked(self):
        if self.path.is_symlink() or self.lock_path.is_symlink():
            raise RuntimeError("BUDGET_FILE_IS_SYMLINK")
        flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(self.lock_path, flags, 0o600)
        try:
            os.fchmod(fd, 0o600)
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)

    def _load(self):
        if self.path.is_symlink():
            raise RuntimeError("BUDGET_FILE_IS_SYMLINK")
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(self.path, flags)
        try:
            with os.fdopen(fd, "r", encoding="utf-8") as stream:
                self.state = json.load(stream)
        except Exception:
            # fdopen owns and closes fd once constructed.
            raise
        self._validate_existing()

    def _validate_existing(self):
        if self.state.get("schema_version") != 2:
            raise RuntimeError("BUDGET_SCHEMA_MISMATCH")
        if self.state.get("identity") != self.identity:
            raise RuntimeError("BUDGET_IDENTITY_MISMATCH")
        if self.state.get("limits") != {
            "max_tokens": self.max_tokens,
            "max_seconds": self.max_seconds,
        }:
            raise RuntimeError("BUDGET_LIMITS_MISMATCH")

        expected_types = {
            "reservations": dict,
            "spent": dict,
            "sessions": list,
            "overruns": list,
        }
        for key, expected_type in expected_types.items():
            if not isinstance(self.state.get(key), expected_type):
                raise RuntimeError("BUDGET_STATE_INVALID")

        for key in ("reported_tokens", "estimated_tokens", "elapsed_seconds"):
            value = self.state["spent"].get(key)
            if not isinstance(value, (int, float)) or value < 0:
                raise RuntimeError("BUDGET_ACCOUNTING_INVALID")

    def _save(self):
        self.state["updated_at"] = _utc_now()
        _atomic_write(self.path, self.state)

    def _remaining_unlocked(self):
        spent = self.state["spent"]
        reservations = list(self.state["reservations"].values())
        used_tokens = spent["reported_tokens"] + spent["estimated_tokens"]
        reserved_tokens = sum(x["reserved_tokens"] for x in reservations)
        reserved_seconds = sum(x["reserved_seconds"] for x in reservations)
        return {
            "remaining_tokens": max(0, self.max_tokens - used_tokens - reserved_tokens),
            "remaining_seconds": max(0.0, self.max_seconds - spent["elapsed_seconds"] - reserved_seconds),
            "reported_tokens": spent["reported_tokens"],
            "estimated_tokens": spent["estimated_tokens"],
            "elapsed_seconds": spent["elapsed_seconds"],
            "reserved_tokens": reserved_tokens,
            "reserved_seconds": reserved_seconds,
        }

    def remaining(self):
        with self._locked():
            self._load()
            return self._remaining_unlocked()

    def reserve(self, session_key):
        if not isinstance(session_key, str) or not session_key.strip():
            raise ValueError("BUDGET_SESSION_KEY_INVALID")

        with self._locked():
            self._load()

            if self.state["status"] == "EXCEEDED":
                raise RuntimeError("BATCH_BUDGET_OVERRUN_BLOCKED")
            if self.state["reservations"]:
                raise RuntimeError("BUDGET_RESERVATION_ALREADY_ACTIVE")
            if any(x["session_key"] == session_key for x in self.state["sessions"]):
                raise RuntimeError("BUDGET_SESSION_ALREADY_SETTLED")

            balance = self._remaining_unlocked()
            tokens = balance["remaining_tokens"]
            seconds = balance["remaining_seconds"]

            if tokens <= 0:
                self.state["status"] = "EXHAUSTED_TOKENS"
                self._save()
                raise RuntimeError("BATCH_TOKEN_BUDGET_EXHAUSTED")
            if seconds <= 0:
                self.state["status"] = "EXHAUSTED_TIME"
                self._save()
                raise RuntimeError("BATCH_TIME_BUDGET_EXHAUSTED")

            self.state["reservations"][session_key] = {
                "session_key": session_key,
                "reserved_tokens": tokens,
                "reserved_seconds": seconds,
                "reserved_at": _utc_now(),
            }
            self.state["status"] = "RUNNING"
            self._save()

            return {
                "max_total_tokens": tokens,
                "max_total_seconds": max(1, math.floor(seconds)),
                "max_steps": 120,
                "max_context_tokens": 36_864,
                "max_generation_tokens": 5_000,
            }

    def settle(
        self, session_key, *, elapsed_seconds,
        reported_tokens, estimated_tokens, status,
    ):
        if (isinstance(elapsed_seconds, bool)
                or not isinstance(elapsed_seconds, (int, float))
                or not math.isfinite(elapsed_seconds) or elapsed_seconds < 0):
            raise ValueError("BUDGET_SETTLEMENT_VALUE_INVALID")
        for value in (reported_tokens, estimated_tokens):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError("BUDGET_SETTLEMENT_VALUE_INVALID")

        with self._locked():
            self._load()
            reservation = self.state["reservations"].get(session_key)
            if reservation is None:
                raise RuntimeError("BUDGET_RESERVATION_NOT_FOUND")

            elapsed = float(elapsed_seconds)
            reported = int(reported_tokens)
            estimated = int(estimated_tokens)
            actual_tokens = reported + estimated

            token_overrun = max(0, actual_tokens - reservation["reserved_tokens"])
            time_overrun = max(0.0, elapsed - reservation["reserved_seconds"])
            exceeded = token_overrun > 0 or time_overrun > 0

            self.state["spent"]["elapsed_seconds"] += elapsed
            self.state["spent"]["reported_tokens"] += reported
            self.state["spent"]["estimated_tokens"] += estimated

            record = {
                "session_key": session_key,
                "elapsed_seconds": elapsed,
                "reported_tokens": reported,
                "estimated_tokens": estimated,
                "actual_total_tokens": actual_tokens,
                "reserved_tokens": reservation["reserved_tokens"],
                "reserved_seconds": reservation["reserved_seconds"],
                "token_overrun": token_overrun,
                "time_overrun_seconds": time_overrun,
                "status": str(status),
                "settled_at": _utc_now(),
            }
            self.state["sessions"].append(record)
            del self.state["reservations"][session_key]

            if exceeded:
                self.state["overruns"].append(record)
                self.state["status"] = "EXCEEDED"
            else:
                balance = self._remaining_unlocked()
                if balance["remaining_tokens"] <= 0:
                    self.state["status"] = "EXHAUSTED_TOKENS"
                elif balance["remaining_seconds"] <= 0:
                    self.state["status"] = "EXHAUSTED_TIME"
                else:
                    self.state["status"] = "READY"

            self._save()
            return {
                **self._remaining_unlocked(),
                "status": self.state["status"],
                "overrun": exceeded,
                "token_overrun": token_overrun,
                "time_overrun_seconds": time_overrun,
            }

    def summary(self):
        with self._locked():
            self._load()
            return {
                "identity": self.identity,
                "limits": self.state["limits"],
                "accounting": self._remaining_unlocked(),
                "status": self.state["status"],
                "settled_sessions": len(self.state["sessions"]),
                "active_reservations": list(self.state["reservations"]),
                "overruns": len(self.state["overruns"]),
                "state_sha256": hashlib.sha256(
                    json.dumps(self.state, sort_keys=True, ensure_ascii=False).encode("utf-8")
                ).hexdigest(),
            }
