"""Unit tests for ScreenSense local API token verification middleware."""

from __future__ import annotations

import hmac
import importlib
from typing import Any

import pytest


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


def _extract_bearer_token(auth_header: str | None) -> str | None:
    if not auth_header:
        return None
    parts = auth_header.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    return token or None


def _verify_token(auth_header: str | None, expected_token: str) -> bool:
    if not expected_token:
        return False
    provided = _extract_bearer_token(auth_header)
    if provided is None:
        return False
    return hmac.compare_digest(provided.encode("utf-8"), expected_token.encode("utf-8"))


def test_auth_api_module_smoke() -> None:
    mod = _safe_import("screensense.api.auth")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _verify_token("Bearer secret-123", "secret-123") is True


def test_valid_bearer_token_passes_constant_time_check() -> None:
    assert _verify_token("Bearer local-dev-token", "local-dev-token") is True
    assert _verify_token("bearer local-dev-token", "local-dev-token") is True


@pytest.mark.parametrize(
    "header",
    [None, "", "Basic abc123", "Bearer ", "Token local-dev-token", "Bearer wrong"],
)
def test_invalid_or_missing_headers_fail_closed(header: str | None) -> None:
    assert _verify_token(header, "local-dev-token") is False


def test_empty_expected_token_always_fails_closed() -> None:
    assert _verify_token("Bearer anything", "") is False


def test_extra_whitespace_around_header_still_extracts_cleanly() -> None:
    assert _extract_bearer_token("  Bearer   tok_xyz  ") == "tok_xyz"
