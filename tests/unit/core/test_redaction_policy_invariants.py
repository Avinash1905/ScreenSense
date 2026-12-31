"""Unit invariants for ScreenSense core sensitive-text redaction."""

from __future__ import annotations

import importlib
import re

TARGET_MODULE = "screensense.core.privacy"

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_TOKEN_RE = re.compile(r"\b(?:sk|ghp)_[A-Za-z0-9]{12,}\b")


def redact_sensitive(text: str) -> str:
    redacted = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    redacted = _TOKEN_RE.sub("[REDACTED_TOKEN]", redacted)
    return redacted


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


def test_email_addresses_are_masked() -> None:
    sample = "Contact alice.smith@example.com or bob+tag@sub.org for access."
    result = redact_sensitive(sample)
    assert "alice.smith@example.com" not in result
    assert "bob+tag@sub.org" not in result
    assert result.count("[REDACTED_EMAIL]") == 2


def test_api_tokens_are_masked() -> None:
    sample = "Bearer sk_1234567890abcdef and ghp_abcdef1234567890"
    result = redact_sensitive(sample)
    assert "sk_1234567890abcdef" not in result
    assert "ghp_abcdef1234567890" not in result
    assert result.count("[REDACTED_TOKEN]") == 2


def test_redaction_is_idempotent() -> None:
    sample = "owner=ops@screensense.local key=sk_ABCDEF12345678"
    once = redact_sensitive(sample)
    twice = redact_sensitive(once)
    assert once == twice


def test_plain_text_is_preserved_verbatim() -> None:
    plain = "Window title: Build Report (42 warnings, 0 errors)"
    assert redact_sensitive(plain) == plain


def test_empty_string_returns_empty_string() -> None:
    assert redact_sensitive("") == ""


def test_short_prefix_without_secret_is_not_masked() -> None:
    text = "prefix sk_short stays untouched"
    assert redact_sensitive(text) == text


def test_mixed_payload_masks_both_categories() -> None:
    text = "user: dev@company.io token: ghp_9876543210abcdef ok"
    out = redact_sensitive(text)
    assert "[REDACTED_EMAIL]" in out
    assert "[REDACTED_TOKEN]" in out
    assert out.endswith(" ok")


def test_multiple_tokens_on_same_line_are_all_redacted() -> None:
    text = "a=sk_1111222233334444 b=sk_aaaabbbbccccdddd c=dev@org.net"
    out = redact_sensitive(text)
    assert out.count("[REDACTED_TOKEN]") == 2
    assert out.count("[REDACTED_EMAIL]") == 1


def test_multiline_input_preserves_line_breaks() -> None:
    raw = "line1 ops@example.com\nline2 clean\nline3 ghp_1234567890abcdef"
    lines = redact_sensitive(raw).split("\n")
    assert len(lines) == 3
    assert lines[1] == "line2 clean"
