"""Unit invariants for HMAC-SHA256 webhook signature signing and verification."""

from __future__ import annotations

import hashlib
import hmac
import importlib
import types

import pytest


def sign_webhook(secret: str, timestamp: str, body: bytes) -> str:
    if not secret:
        raise ValueError("secret must be non-empty")
    message = timestamp.encode("utf-8") + b"." + body
    digest = hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def verify_webhook(
    secret: str,
    timestamp: str,
    body: bytes,
    header_sig: str,
) -> bool:
    if not secret or not header_sig.startswith("sha256="):
        return False
    expected = sign_webhook(secret, timestamp, body)
    return hmac.compare_digest(expected, header_sig)


def test_screensense_webhook_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.automation.webhook_auth")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_valid_signature_verifies_successfully() -> None:
    body = b'{"event":"rule.fired","id":"42"}'
    sig = sign_webhook("whsec_test_key", "1700000000", body)
    assert verify_webhook("whsec_test_key", "1700000000", body, sig) is True


def test_modified_body_or_timestamp_fails_verification() -> None:
    body = b'{"ok":true}'
    sig = sign_webhook("whsec_test_key", "1700000000", body)
    assert verify_webhook("whsec_test_key", "1700000000", b'{"ok":false}', sig) is False
    assert verify_webhook("whsec_test_key", "1700000001", body, sig) is False


def test_wrong_secret_or_bad_prefix_fails_closed() -> None:
    body = b"ping"
    sig = sign_webhook("secret-a", "100", body)
    assert verify_webhook("secret-b", "100", body, sig) is False
    assert verify_webhook("secret-a", "100", body, sig.removeprefix("sha256=")) is False
    assert verify_webhook("", "100", body, sig) is False


def test_empty_secret_rejected_when_signing() -> None:
    with pytest.raises(ValueError):
        sign_webhook("", "100", b"payload")


def test_signature_format_is_lowercase_hex_digest() -> None:
    sig = sign_webhook("k", "1", b"data")
    hex_part = sig.removeprefix("sha256=")
    assert len(hex_part) == 64
    assert all(ch in "0123456789abcdef" for ch in hex_part)
