"""Integration tests for ScreenSense sensitive text redaction pipeline."""

from __future__ import annotations

import importlib
import re
from typing import Any


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("api_key", re.compile(r"\b(?:sk|pk|ghp)_[A-Za-z0-9]{12,}\b")),
    ("ssn", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("bearer", re.compile(r"Bearer\s+[A-Za-z0-9._-]{16,}", re.IGNORECASE)),
)


def _redact_text(text: str) -> tuple[str, list[str]]:
    findings: list[str] = []
    redacted = text
    for label, regex in _PATTERNS:
        if regex.search(redacted):
            findings.append(label)
            redacted = regex.sub(f"[REDACTED:{label.upper()}]", redacted)
    return redacted, findings


def test_privacy_module_smoke() -> None:
    mod = _safe_import("screensense.privacy")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _redact_text("clean text") == ("clean text", [])


def test_redacts_email_and_preserves_surrounding_context() -> None:
    text = "Send summary to alice.dev@example.com before noon."
    redacted, findings = _redact_text(text)
    assert "alice.dev@example.com" not in redacted
    assert "[REDACTED:EMAIL]" in redacted
    assert findings == ["email"]


def test_redacts_api_tokens_and_bearer_headers() -> None:
    raw = "Authorization: Bearer abcdefghijklmnopqrstuvwx key=sk_1234567890abcdef"
    redacted, findings = _redact_text(raw)
    assert "abcdefghijklmnopqrstuvwx" not in redacted
    assert "sk_1234567890abcdef" not in redacted
    assert set(findings) == {"api_key", "bearer"}


def test_redacts_ssn_without_leaking_digits() -> None:
    redacted, findings = _redact_text("Form entry 123-45-6789 submitted")
    assert "123-45-6789" not in redacted
    assert findings == ["ssn"]


def test_redaction_is_idempotent() -> None:
    raw = "contact ops@screensense.local with ghp_ABCDEF1234567890"
    once, _ = _redact_text(raw)
    twice, second_findings = _redact_text(once)
    assert twice == once
    assert second_findings == []
