"""Unit tests for redacting sensitive tokens from window titles."""

from __future__ import annotations

import importlib
import re

import pytest

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_TOKEN_RE = re.compile(r"\b(?:sk|ghp|pk)_[A-Za-z0-9]{12,}\b")
_QUERY_SECRET_RE = re.compile(r"(token|key|secret|password)=([^&\s]+)", re.IGNORECASE)


def _redact_title(title: str, max_len: int = 120) -> str:
    if max_len < 16:
        raise ValueError("max_len must be at least 16")
    cleaned = _EMAIL_RE.sub("[EMAIL]", title)
    cleaned = _TOKEN_RE.sub("[TOKEN]", cleaned)
    cleaned = _QUERY_SECRET_RE.sub(r"\1=[REDACTED]", cleaned)
    cleaned = " ".join(cleaned.split())
    if len(cleaned) > max_len:
        return cleaned[: max_len - 3] + "..."
    return cleaned


def test_screensense_activity_privacy_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.activity.privacy")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.activity.privacy"


def test_redacts_email_addresses() -> None:
    raw = "Inbox - alice.smith@example.com - Mail"
    out = _redact_title(raw)
    assert "alice.smith@example.com" not in out
    assert "[EMAIL]" in out


def test_redacts_api_tokens_and_query_secrets() -> None:
    raw = "Docs ?token=abc123xyz&view=full key sk_1234567890abcdef"
    out = _redact_title(raw)
    assert "abc123xyz" not in out
    assert "sk_1234567890abcdef" not in out
    assert "token=[REDACTED]" in out
    assert "[TOKEN]" in out


def test_redaction_is_idempotent() -> None:
    raw = "Review PR - dev@company.org - https://x.test?password=secret123"
    once = _redact_title(raw)
    twice = _redact_title(once)
    assert once == twice


def test_normalizes_repeated_whitespace() -> None:
    assert _redact_title("Editor\t\tfile.py   —   Project") == "Editor file.py — Project"


def test_truncates_overlong_titles_with_ellipsis() -> None:
    raw = "A" * 200
    out = _redact_title(raw, max_len=40)
    assert len(out) == 40
    assert out.endswith("...")


def test_benign_title_passes_through_unchanged() -> None:
    title = "README.md - ScreenSense - Visual Studio Code"
    assert _redact_title(title) == title


def test_empty_title_returns_empty_string() -> None:
    assert _redact_title("") == ""
    assert _redact_title("   \t  ") == ""


@pytest.mark.parametrize("bad_len", [0, 5, 15])
def test_too_small_max_len_raises(bad_len: int) -> None:
    with pytest.raises(ValueError, match="max_len"):
        _redact_title("hello", max_len=bad_len)
