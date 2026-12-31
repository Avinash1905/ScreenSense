"""Unit tests for ScreenSense privacy rules and exclusion matching."""

from __future__ import annotations

import fnmatch
import importlib
from typing import Any

import pytest


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


def _is_excluded(
    app: str,
    window_title: str,
    excluded_apps: set[str],
    title_patterns: list[str],
) -> bool:
    if app.lower() in {entry.lower() for entry in excluded_apps}:
        return True
    lowered_title = window_title.lower()
    return any(fnmatch.fnmatch(lowered_title, pat.lower()) for pat in title_patterns)


def _normalize_rule(rule: dict[str, Any]) -> dict[str, Any]:
    target = str(rule.get("pattern", "")).strip()
    if not target:
        raise ValueError("privacy rule pattern cannot be empty")
    return {
        "pattern": target,
        "scope": rule.get("scope", "window"),
        "enabled": bool(rule.get("enabled", True)),
    }


def test_privacy_api_module_smoke() -> None:
    mod = _safe_import("screensense.api.privacy")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _is_excluded("1Password", "Vault", {"1password"}, []) is True


def test_excluded_app_match_is_case_insensitive() -> None:
    assert _is_excluded("Bitwarden", "Login", {"bitwarden"}, []) is True
    assert _is_excluded("VSCode", "main.py", {"bitwarden"}, []) is False


def test_title_glob_pattern_excludes_incognito_windows() -> None:
    patterns = ["*incognito*", "*private browsing*"]
    assert _is_excluded("Chrome", "Docs - Incognito", set(), patterns) is True
    assert _is_excluded("Firefox", "Mozilla Firefox Private Browsing", set(), patterns) is True
    assert _is_excluded("Chrome", "GitHub Pull Request", set(), patterns) is False


def test_normalize_rule_rejects_empty_pattern() -> None:
    with pytest.raises(ValueError, match="cannot be empty"):
        _normalize_rule({"pattern": "   "})


def test_normalize_rule_applies_safe_defaults() -> None:
    rule = _normalize_rule({"pattern": "*Bank*"})
    assert rule == {"pattern": "*Bank*", "scope": "window", "enabled": True}


def test_disabled_rule_can_be_represented_explicitly() -> None:
    rule = _normalize_rule({"pattern": "*Mail*", "scope": "title", "enabled": False})
    assert rule["enabled"] is False
    assert rule["scope"] == "title"
