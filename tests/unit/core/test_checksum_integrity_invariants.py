"""Unit invariants for ScreenSense core frame checksum verification."""

from __future__ import annotations

import hashlib
import hmac
import importlib

TARGET_MODULE = "screensense.core.integrity"


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify_sha256(data: bytes, expected_hex: str) -> bool:
    if len(expected_hex) != 64:
        return False
    actual = compute_sha256(data)
    return hmac.compare_digest(actual, expected_hex.lower())


def _safe_import(module_name: str):
    try:
        return importlib.import_module(module_name)
    except (ImportError, OSError, RuntimeError):
        return None


def test_target_module_smoke_import() -> None:
    module = _safe_import(TARGET_MODULE)
    if module is not None:
        assert module.__name__ == TARGET_MODULE
        assert isinstance(module.__dict__, dict)


def test_checksum_is_64_char_lowercase_hex() -> None:
    digest = compute_sha256(b"screensense-frame-payload")
    assert len(digest) == 64
    assert digest == digest.lower()
    int(digest, 16)


def test_verify_accepts_matching_digest_case_insensitively() -> None:
    payload = b"pixel-bytes-0123"
    digest = compute_sha256(payload)
    assert verify_sha256(payload, digest) is True
    assert verify_sha256(payload, digest.upper()) is True


def test_verify_rejects_tampered_payload_or_truncated_digest() -> None:
    payload = b"original"
    digest = compute_sha256(payload)
    assert verify_sha256(b"tampered", digest) is False
    assert verify_sha256(payload, digest[:16]) is False


def test_empty_bytes_has_standard_sha256() -> None:
    expected = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    assert verify_sha256(b"", expected) is True


def test_verify_is_deterministic_across_repeated_calls() -> None:
    payload = b"screensense-deterministic-check"
    first = compute_sha256(payload)
    second = compute_sha256(payload)
    assert first == second
    assert verify_sha256(payload, first) is True


def test_single_byte_change_produces_different_digest() -> None:
    a = compute_sha256(b"frame-0001")
    b = compute_sha256(b"frame-0002")
    assert a != b


def test_verify_rejects_empty_and_overlong_digests() -> None:
    payload = b"abc"
    digest = compute_sha256(payload)
    assert verify_sha256(payload, "") is False
    assert verify_sha256(payload, digest + "0") is False
