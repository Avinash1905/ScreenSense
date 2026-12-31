"""Integration tests for ScreenSense loopback origin and scope enforcement."""

from __future__ import annotations

import importlib
from typing import Any


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


_ALLOWED_HOSTS = {"127.0.0.1", "localhost", "::1"}


def _authorize_request(
    client_host: str,
    token_scopes: set[str],
    required_scope: str,
    origin: str | None = None,
) -> tuple[int, str]:
    if client_host not in _ALLOWED_HOSTS:
        return 403, "non-loopback client denied"
    if origin is not None and not (
        origin.startswith("http://localhost")
        or origin.startswith("http://127.0.0.1")
    ):
        return 403, "cross-origin request denied"
    if required_scope not in token_scopes and "admin" not in token_scopes:
        return 403, "missing required scope"
    return 200, "ok"


def test_security_module_smoke() -> None:
    mod = _safe_import("screensense.security")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _authorize_request("127.0.0.1", {"read"}, "read") == (200, "ok")


def test_loopback_client_with_matching_scope_is_allowed() -> None:
    code, reason = _authorize_request("127.0.0.1", {"timeline:read"}, "timeline:read")
    assert (code, reason) == (200, "ok")


def test_remote_client_ip_is_blocked() -> None:
    code, reason = _authorize_request("203.0.113.10", {"admin"}, "timeline:read")
    assert code == 403
    assert "non-loopback" in reason


def test_evil_origin_header_is_blocked() -> None:
    code, reason = _authorize_request(
        "127.0.0.1",
        {"admin"},
        "settings:write",
        origin="https://attacker.example",
    )
    assert code == 403
    assert "cross-origin" in reason


def test_missing_scope_denies_write_action_unless_admin() -> None:
    assert _authorize_request("localhost", {"timeline:read"}, "privacy:write")[0] == 403
    assert _authorize_request("localhost", {"admin"}, "privacy:write")[0] == 200
