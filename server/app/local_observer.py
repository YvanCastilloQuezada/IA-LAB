from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
import time
from pathlib import Path
from typing import Any

from app.project_memory import (
    ActivityEventInput,
    MAX_ACTIVITY_EVENT_BYTES,
    activity_event_canonical_json,
)
from app.local_observer_outbox import SQLiteEventOutbox


class ObserverError(RuntimeError):
    """Error controlado durante la inspección de un repositorio."""


SENSITIVE_EXACT_NAMES = {
    ".env",
    ".env.local",
    ".env.production",
    "credentials",
    "credentials.json",
    "secrets.json",
    "id_rsa",
    "id_ed25519",
    "token",
    "api_token",
    "access_token",
    "refresh_token",
    "auth_token",
}

SENSITIVE_SUFFIXES = (
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    ".keystore",
)

SENSITIVE_NAME_PARTS = (
    "secret",
    "credential",
    "password",
    "private_key",
)

GIT_TIMEOUT_SECONDS = 15
FILE_READ_CHUNK_SIZE = 1024 * 1024


def _git(root: Path, *args: str, check: bool = True) -> bytes:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
            timeout=GIT_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ObserverError(f"No se pudo ejecutar Git: {exc}") from exc

    if check and result.returncode != 0:
        message = result.stderr.decode("utf-8", errors="replace").strip()
        raise ObserverError(message or "Git devolvió un error.")

    return result.stdout


def _repository_root(path: str | Path) -> Path:
    candidate = Path(path).expanduser().resolve()

    if not candidate.exists() or not candidate.is_dir():
        raise ObserverError("La ruta del repositorio no existe o no es un directorio.")

    output = _git(candidate, "rev-parse", "--show-toplevel")
    return Path(os.fsdecode(output.strip())).resolve()


def _is_sensitive_path(relative_path: str) -> bool:
    normalized = relative_path.replace("\\", "/")
    parts = [part.lower() for part in normalized.split("/") if part]

    if not parts:
        return True

    for part in parts:
        if part in SENSITIVE_EXACT_NAMES:
            return True
        if part.endswith(SENSITIVE_SUFFIXES):
            return True
        if any(marker in part for marker in SENSITIVE_NAME_PARTS):
            return True

    return False


def _validate_relative_path(relative_path: str) -> list[str]:
    if not relative_path or "\x00" in relative_path:
        raise ObserverError("Ruta vacía o con caracteres NUL.")

    normalized = relative_path.replace("\\", "/")

    if normalized.startswith("/") or ".." in normalized.split("/"):
        raise ObserverError("Ruta absoluta o con traversal.")

    parts = normalized.split("/")

    if any(part in ("", ".", "..") for part in parts):
        raise ObserverError("La ruta contiene componentes no permitidos.")

    return parts


def _sha256(data: bytes | None) -> str | None:
    if data is None:
        return None
    return hashlib.sha256(data).hexdigest()


def _stat_signature(info: os.stat_result) -> tuple[int, ...]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _worktree_sha256(root: Path, relative_path: str) -> str | None:
    """
    Calcula el hash del archivo sin cargarlo completo en memoria.

    Los directorios intermedios se abren con O_NOFOLLOW.
    Un symlink final se representa mediante el hash de su destino textual.
    """
    parts = _validate_relative_path(relative_path)

    if not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY"):
        raise ObserverError("La plataforma no ofrece las garantías de apertura segura requeridas.")

    directory_fd = None
    opened_fds: list[int] = []

    try:
        directory_fd = os.open(
            root,
            os.O_RDONLY | os.O_DIRECTORY,
        )
        opened_fds.append(directory_fd)

        for component in parts[:-1]:
            try:
                next_fd = os.open(
                    component,
                    os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                    dir_fd=directory_fd,
                )
            except FileNotFoundError:
                return None
            except OSError as exc:
                raise ObserverError(
                    f"No se pudo abrir de forma segura el directorio {component!r}: {exc}"
                ) from exc

            opened_fds.append(next_fd)
            directory_fd = next_fd

        filename = parts[-1]

        try:
            before = os.stat(
                filename,
                dir_fd=directory_fd,
                follow_symlinks=False,
            )
        except FileNotFoundError:
            return None

        if stat.S_ISLNK(before.st_mode):
            target = os.readlink(filename, dir_fd=directory_fd)
            after = os.stat(
                filename,
                dir_fd=directory_fd,
                follow_symlinks=False,
            )

            if _stat_signature(before) != _stat_signature(after):
                raise ObserverError("El symlink cambió durante el escaneo.")

            return hashlib.sha256(os.fsencode(target)).hexdigest()

        if not stat.S_ISREG(before.st_mode):
            raise ObserverError("El observador solo admite archivos regulares y symlinks finales.")

        try:
            file_fd = os.open(
                filename,
                os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0),
                dir_fd=directory_fd,
            )
        except OSError as exc:
            raise ObserverError(f"No se pudo abrir el archivo de forma segura: {exc}") from exc

        try:
            opened_before = os.fstat(file_fd)

            if not stat.S_ISREG(opened_before.st_mode):
                raise ObserverError("El archivo dejó de ser un archivo regular.")

            if _stat_signature(before) != _stat_signature(opened_before):
                raise ObserverError("El archivo cambió antes de comenzar su lectura.")

            digest = hashlib.sha256()

            with os.fdopen(file_fd, "rb", closefd=False) as stream:
                while True:
                    chunk = stream.read(FILE_READ_CHUNK_SIZE)
                    if not chunk:
                        break
                    digest.update(chunk)

            opened_after = os.fstat(file_fd)

            try:
                path_after = os.stat(
                    filename,
                    dir_fd=directory_fd,
                    follow_symlinks=False,
                )
            except FileNotFoundError as exc:
                raise ObserverError("El archivo desapareció durante el escaneo.") from exc

            if (
                _stat_signature(opened_before) != _stat_signature(opened_after)
                or _stat_signature(opened_after) != _stat_signature(path_after)
            ):
                raise ObserverError("El archivo cambió durante el escaneo.")

            return digest.hexdigest()
        finally:
            os.close(file_fd)

    finally:
        for fd in reversed(opened_fds):
            try:
                os.close(fd)
            except OSError:
                pass


def _git_blob_sha256(root: Path, revision_path: str) -> str | None:
    """
    Resuelve un objeto Git y calcula su hash leyendo el blob por streaming.
    """
    try:
        resolved = subprocess.run(
            [
                "git", "-C", str(root),
                "rev-parse", "--verify", "--quiet",
                revision_path,
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
            timeout=GIT_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ObserverError(f"No se pudo resolver el objeto Git: {exc}") from exc

    if resolved.returncode == 1:
        return None

    if resolved.returncode != 0:
        message = resolved.stderr.decode("utf-8", errors="replace").strip()
        raise ObserverError(message or "Git no pudo resolver el objeto.")

    oid = resolved.stdout.decode("ascii", errors="strict").strip()

    if len(oid) not in (40, 64) or any(
        char not in "0123456789abcdefABCDEF" for char in oid
    ):
        raise ObserverError("Git devolvió un OID inválido.")

    try:
        process = subprocess.Popen(
            ["git", "-C", str(root), "cat-file", "blob", oid],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except OSError as exc:
        raise ObserverError(f"No se pudo leer el blob Git: {exc}") from exc

    digest = hashlib.sha256()
    deadline = time.monotonic() + GIT_TIMEOUT_SECONDS

    try:
        assert process.stdout is not None

        while True:
            if time.monotonic() > deadline:
                process.kill()
                process.wait()
                raise ObserverError("Timeout leyendo un objeto Git.")

            chunk = process.stdout.read(FILE_READ_CHUNK_SIZE)

            if not chunk:
                break

            digest.update(chunk)

        return_code = process.wait(timeout=max(0.1, deadline - time.monotonic()))

        if return_code != 0:
            stderr = process.stderr.read() if process.stderr else b""
            message = stderr.decode("utf-8", errors="replace").strip()
            raise ObserverError(message or "Git no pudo leer el blob.")

        return digest.hexdigest()

    except subprocess.TimeoutExpired as exc:
        process.kill()
        process.wait()
        raise ObserverError("Timeout leyendo un objeto Git.") from exc
    finally:
        if process.stdout:
            process.stdout.close()
        if process.stderr:
            process.stderr.close()


def _parse_status(output: bytes) -> list[dict[str, str]]:
    """Parsea git status --porcelain=v1 -z, incluidos los renombrados."""
    tokens = output.split(b"\0")
    changes: list[dict[str, str]] = []
    index = 0

    while index < len(tokens):
        token = tokens[index]
        index += 1

        if not token:
            continue

        if len(token) < 4 or token[2:3] != b" ":
            raise ObserverError("Formato inesperado en la salida de git status.")

        status = token[:2].decode("ascii", errors="replace")
        path = os.fsdecode(token[3:])
        original_path = None

        if "R" in status or "C" in status:
            if index >= len(tokens) or not tokens[index]:
                raise ObserverError("Git indicó un renombrado sin ruta de origen.")
            original_path = os.fsdecode(tokens[index])
            index += 1

        changes.append({
            "status": status,
            "path": path,
            "original_path": original_path or "",
        })

    return changes


def _change_kind(status: str) -> str:
    if "R" in status:
        return "renamed"
    if "C" in status:
        return "copied"
    if "D" in status:
        return "deleted"
    if "A" in status or status == "??":
        return "added"
    return "modified"


def _event_for_change(
    root: Path,
    repository: str,
    branch: str | None,
    head: str,
    change: dict[str, str],
    producer_id: str,
    source_instance_id: str,
) -> dict[str, Any]:
    path = change["path"]
    original_path = change["original_path"]
    status = change["status"]

    baseline_path = original_path or path

    before_hash = _git_blob_sha256(root, f"HEAD:{baseline_path}")
    index_hash = _git_blob_sha256(root, f":{path}")
    after_hash = _worktree_sha256(root, path)

    kind = _change_kind(status)

    payload = {
        "observer_version": "LO-01",
        "git_status_xy": status,
        "staged": status[0] not in (" ", "?"),
        "unstaged": status[1] not in (" ", "?"),
        "untracked": status == "??",
        "index_sha256": index_hash,
        "original_path": original_path or None,
        "hash_scope": {
            "before": "HEAD",
            "index": "Git index",
            "after": "working tree",
        },
    }

    identity = {
        "repository": repository,
        "branch": branch,
        "git_head": head,
        "file_path": path,
        "change_kind": kind,
        "status": status,
        "before_sha256": before_hash,
        "index_sha256": index_hash,
        "after_sha256": after_hash,
        "original_path": original_path or None,
    }

    canonical = json.dumps(
        identity,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    idempotency_key = hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    event = {
        "schema_version": 2,
        "event_type": "file_changed",
        "source": "local_observer",
        "summary": f"Git worktree change detected: {kind}",
        "producer_id": producer_id,
        "source_instance_id": source_instance_id,
        "idempotency_key": idempotency_key,
        "repository": repository,
        "branch": branch,
        "git_head": head,
        "file_path": path,
        "change_kind": kind,
        "before_sha256": before_hash,
        "after_sha256": after_hash,
        "redaction_status": "not_assessed",
        "confidence": 1.0,
        "payload": payload,
    }

    try:
        validated = ActivityEventInput.model_validate(event)
        canonical_event = activity_event_canonical_json(validated)
    except Exception as exc:
        raise ObserverError(f"El evento no cumple el contrato ActivityEventInput: {exc}") from exc

    if len(canonical_event.encode("utf-8")) > MAX_ACTIVITY_EVENT_BYTES:
        raise ObserverError("El evento supera el límite de 64 KiB del Ledger.")

    return validated.model_dump(mode="json")


def scan_worktree(
    repository_path: str | Path,
    *,
    producer_id: str,
    source_instance_id: str,
) -> dict[str, Any]:
    """
    Inspecciona cambios Git sin modificar el repositorio.

    No envía eventos al API ni persiste resultados.
    """
    if not producer_id or producer_id != producer_id.strip():
        raise ValueError("producer_id es obligatorio y no puede tener espacios exteriores.")

    if not source_instance_id or source_instance_id != source_instance_id.strip():
        raise ValueError("source_instance_id es obligatorio y no puede tener espacios exteriores.")

    root = _repository_root(repository_path)

    head_output = _git(root, "rev-parse", "--verify", "HEAD", check=False)

    if not head_output.strip():
        raise ObserverError("El repositorio todavía no tiene un commit HEAD.")

    head = os.fsdecode(head_output.strip())

    branch_output = _git(
        root, "symbolic-ref", "--quiet", "--short", "HEAD", check=False
    )
    branch = os.fsdecode(branch_output.strip()) if branch_output.strip() else None

    status_output = _git(
        root,
        "status",
        "--porcelain=v1",
        "-z",
        "--untracked-files=all",
        "--renames",
    )

    parsed = _parse_status(status_output)

    events = []
    excluded = []

    for change in parsed:
        path = change["path"]
        original_path = change["original_path"]

        if _is_sensitive_path(path) or (
            original_path and _is_sensitive_path(original_path)
        ):
            excluded.append({
                "file_path": path,
                "reason": "sensitive_path",
            })
            continue

        events.append(
            _event_for_change(
                root,
                str(root),
                branch,
                head,
                change,
                producer_id,
                source_instance_id,
            )
        )

    return {
        "observer": "local_observer",
        "observer_version": "LO-01",
        "repository": str(root),
        "repository_name": root.name,
        "branch": branch,
        "git_head": head,
        "read_only": True,
        "events_count": len(events),
        "excluded_count": len(excluded),
        "events": events,
        "excluded": excluded,
    }


def persist_observer_scan(
    repository_path: str | Path,
    producer_id: str,
    source_instance_id: str,
    *,
    outbox: SQLiteEventOutbox,
) -> dict[str, Any]:
    """Scan a repository and durably enqueue its events in the local Outbox.

    Enqueue is per event, not atomic across the complete scan. This function
    never writes directly to the central Activity Ledger.
    A failure returns an explicit failed/partial_failure status and preserves
    receipts for events already persisted.
    """
    result = scan_worktree(
        repository_path,
        producer_id=producer_id,
        source_instance_id=source_instance_id,
    )

    receipts: list[dict[str, Any]] = []
    queued_count = 0
    duplicate_count = 0

    for index, raw_event in enumerate(result["events"]):
        try:
            event = ActivityEventInput.model_validate(raw_event)
            receipt = outbox.enqueue(event)
            if receipt.get("status") not in {"queued", "duplicate", "conflict"}:
                raise RuntimeError("Outbox returned an unrecognized receipt")
        except Exception as exc:
            result["persistence"] = {
                "status": "partial_failure" if receipts else "failed",
                "attempted_count": index + 1,
                "completed_count": len(receipts),
                "queued_count": queued_count,
                "recorded_count": 0,
                "duplicate_count": duplicate_count,
                "receipts": receipts,
                "failed_event_index": index,
                "error_type": type(exc).__name__,
                "error": str(exc),
            }
            return result

        status = receipt["status"]
        is_duplicate = status == "duplicate"
        is_conflict = status == "conflict"
        duplicate_count += int(is_duplicate)
        queued_count += int(status == "queued")
        receipts.append({
            "status": status,
            "event_id": receipt.get("event_id"),
            "recorded": False,
            "queued": status == "queued",
            "duplicate": is_duplicate,
            "conflict": is_conflict,
            "outbox_id": receipt.get("outbox_id"),
        })
        if is_conflict:
            result["persistence"] = {
                "status": "partial_failure" if len(receipts) > 1 else "failed",
                "attempted_count": index + 1,
                "completed_count": index + 1,
                "queued_count": queued_count,
                "recorded_count": 0,
                "duplicate_count": duplicate_count,
                "conflict_count": 1,
                "receipts": receipts,
                "failed_event_index": index,
                "error_type": "OutboxConflict",
                "error": "Idempotency identity reused with different content",
            }
            return result

    result["persistence"] = {
        "status": "completed",
        "attempted_count": len(result["events"]),
        "completed_count": len(receipts),
        "queued_count": queued_count,
        "recorded_count": 0,
        "duplicate_count": duplicate_count,
        "conflict_count": 0,
        "receipts": receipts,
    }
    return result
