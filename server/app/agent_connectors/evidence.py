"""Evidence classification, redaction, and integrity helpers for LO-03D."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any, Mapping

from .contracts import EvidenceStatus

SENSITIVE_KEY_PARTS = (
    "password", "passwd", "secret", "token", "api_key", "apikey",
    "credential", "private_key", "authorization", "cookie", "access_key",
)
SENSITIVE_BASENAMES = {
    ".env", ".env.local", ".env.production", "credentials.json",
    "secrets.json", "id_rsa", "id_ed25519",
}
SENSITIVE_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".keystore"}
REDACTED = "[REDACTED]"
DEFAULT_MAX_BYTES = 16 * 1024


class EvidenceError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class SanitizedEvidence:
    data: dict[str, Any]
    redactions: int
    canonical_sha256: str
    byte_length: int
    evidence_status: str


def _canonical(value: Any) -> bytes:
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise EvidenceError("evidence must contain JSON-compatible finite values") from exc


def _sensitive_key(key: str) -> bool:
    normalized = re.sub(r"[^a-z0-9_]", "", key.lower())
    return any(part in normalized for part in SENSITIVE_KEY_PARTS)


def _sensitive_path(value: str) -> bool:
    normalized = value.replace("\\", "/")
    parts = [part.lower() for part in normalized.split("/") if part]
    if not parts:
        return False
    name = parts[-1]
    return name in SENSITIVE_BASENAMES or any(name.endswith(suffix) for suffix in SENSITIVE_SUFFIXES) or any(
        marker in name for marker in ("secret", "credential", "password", "private_key")
    )


def _sanitize(value: Any, *, key: str | None = None) -> tuple[Any, int]:
    if key is not None and _sensitive_key(key):
        return REDACTED, 1
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        count = 0
        for raw_key, child in value.items():
            if not isinstance(raw_key, str):
                raise EvidenceError("evidence object keys must be strings")
            cleaned, n = _sanitize(child, key=raw_key)
            result[raw_key] = cleaned
            count += n
        return result, count
    if isinstance(value, (list, tuple)):
        result = []
        count = 0
        for child in value:
            cleaned, n = _sanitize(child)
            result.append(cleaned)
            count += n
        return result, count
    if isinstance(value, str):
        # Path values are redacted, not merely the basename, to avoid leaking directories.
        if _sensitive_path(value):
            return REDACTED, 1
        return value, 0
    if value is None or isinstance(value, (bool, int, float)):
        return value, 0
    raise EvidenceError(f"unsupported evidence value type: {type(value).__name__}")


def sanitize_evidence(
    data: Mapping[str, Any],
    *,
    evidence_status: EvidenceStatus | str,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> SanitizedEvidence:
    if not isinstance(data, Mapping):
        raise EvidenceError("data must be a mapping")
    if not isinstance(max_bytes, int) or max_bytes <= 0:
        raise EvidenceError("max_bytes must be a positive integer")
    try:
        status = EvidenceStatus(evidence_status)
    except ValueError as exc:
        raise EvidenceError("invalid evidence_status") from exc
    sanitized, redactions = _sanitize(data)
    encoded = _canonical(sanitized)
    if len(encoded) > max_bytes:
        raise EvidenceError(f"sanitized evidence exceeds {max_bytes} bytes")
    return SanitizedEvidence(
        data=sanitized,
        redactions=redactions,
        canonical_sha256=hashlib.sha256(encoded).hexdigest(),
        byte_length=len(encoded),
        evidence_status=status.value,
    )


def classify_evidence(*, directly_observed: bool, externally_reported: bool = False) -> EvidenceStatus:
    """Prefer the strongest supported provenance; never promote inference to observation."""
    if directly_observed:
        return EvidenceStatus.OBSERVED
    if externally_reported:
        return EvidenceStatus.REPORTED
    return EvidenceStatus.UNKNOWN
