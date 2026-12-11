import hashlib
import pytest

from app.agent_connectors.evidence import (
    EvidenceError, classify_evidence, sanitize_evidence,
)
from app.agent_connectors.contracts import EvidenceStatus


def test_nested_secret_keys_are_redacted():
    result = sanitize_evidence(
        {"tool":"shell","metadata":{"api_token":"abc","safe":"value"}},
        evidence_status=EvidenceStatus.REPORTED,
    )
    assert result.data["metadata"]["api_token"] == "[REDACTED]"
    assert result.data["metadata"]["safe"] == "value"
    assert result.redactions == 1


def test_sensitive_paths_are_redacted():
    result = sanitize_evidence(
        {"path":"/home/user/project/.env.production"},
        evidence_status="observed",
    )
    assert result.data["path"] == "[REDACTED]"
    assert result.redactions == 1


def test_integrity_hash_matches_canonical_sanitized_content():
    result = sanitize_evidence({"b":2,"a":1}, evidence_status="observed")
    expected = hashlib.sha256(b'{"a":1,"b":2}').hexdigest()
    assert result.canonical_sha256 == expected


def test_size_limit_applies_after_redaction():
    with pytest.raises(EvidenceError):
        sanitize_evidence({"large":"x"*1000}, evidence_status="observed", max_bytes=20)


def test_non_json_values_rejected():
    with pytest.raises(EvidenceError):
        sanitize_evidence({"bad": object()}, evidence_status="observed")


def test_inference_never_promoted():
    assert classify_evidence(directly_observed=False) is EvidenceStatus.UNKNOWN
    assert classify_evidence(directly_observed=False, externally_reported=True) is EvidenceStatus.REPORTED
    assert classify_evidence(directly_observed=True, externally_reported=True) is EvidenceStatus.OBSERVED


def test_invalid_limit_rejected():
    with pytest.raises(EvidenceError):
        sanitize_evidence({}, evidence_status="observed", max_bytes=0)
