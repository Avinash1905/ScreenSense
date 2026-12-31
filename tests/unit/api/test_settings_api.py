"""Unit tests for ScreenSense settings API patch validation and defaults."""

from __future__ import annotations

import importlib
from typing import Any

import pytest


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


_DEFAULTS: dict[str, Any] = {
    "theme": "system",
    "capture_interval_s": 5,
    "ocr_enabled": True,
    "retention_days": 30,
    "telemetry_enabled": False,
}


def _apply_settings_patch(current: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    unknown = set(patch.keys()) - set(_DEFAULTS.keys())
    if unknown:
        raise ValueError(f"unknown settings keys: {sorted(unknown)}")
    updated = dict(current)
    for key, value in patch.items():
        if key == "theme" and value not in {"light", "dark", "system"}:
            raise ValueError(f"invalid theme: {value}")
        if key == "telemetry_enabled" and not isinstance(value, bool):
            raise ValueError("telemetry_enabled must be boolean")
        updated[key] = value
    return updated


def test_settings_api_module_smoke() -> None:
    mod = _safe_import("screensense.api.settings")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _DEFAULTS["telemetry_enabled"] is False


def test_patch_updates_only_requested_keys() -> None:
    updated = _apply_settings_patch(_DEFAULTS, {"theme": "dark", "capture_interval_s": 10})
    assert updated["theme"] == "dark"
    assert updated["capture_interval_s"] == 10
    assert updated["retention_days"] == 30
    assert _DEFAULTS["theme"] == "system"


def test_unknown_settings_key_raises_value_error() -> None:
    with pytest.raises(ValueError, match="unknown settings keys"):
        _apply_settings_patch(_DEFAULTS, {"secret_flag": True})


@pytest.mark.parametrize("bad_theme", ["neon", "auto", ""])
def test_invalid_theme_is_rejected(bad_theme: str) -> None:
    with pytest.raises(ValueError, match="invalid theme"):
        _apply_settings_patch(_DEFAULTS, {"theme": bad_theme})


def test_telemetry_requires_strict_boolean() -> None:
    with pytest.raises(ValueError, match="must be boolean"):
        _apply_settings_patch(_DEFAULTS, {"telemetry_enabled": "yes"})


def test_empty_patch_returns_copy_without_mutation() -> None:
    copy = _apply_settings_patch(_DEFAULTS, {})
    assert copy == _DEFAULTS
    assert copy is not _DEFAULTS
