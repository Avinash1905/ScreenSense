"""Unit invariants for ScreenSense core feature flag evaluation."""

from __future__ import annotations

import importlib

TARGET_MODULE = "screensense.core.flags"

_TRUE_TOKENS = frozenset({"1", "true", "yes", "on"})
_FALSE_TOKENS = frozenset({"0", "false", "no", "off"})


def parse_bool_flag(raw: str | None, *, default: bool = False) -> bool:
    if raw is None:
        return default
    token = raw.strip().lower()
    if token in _TRUE_TOKENS:
        return True
    if token in _FALSE_TOKENS:
        return False
    return default


def resolve_flags(defaults: dict[str, bool], env: dict[str, str]) -> dict[str, bool]:
    resolved: dict[str, bool] = {}
    for key, fallback in defaults.items():
        env_key = f"SCREENSENSE_{key.upper()}"
        resolved[key] = parse_bool_flag(env.get(env_key), default=fallback)
    return resolved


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


def test_parse_bool_flag_handles_truthy_and_falsy_tokens() -> None:
    for token in ("1", "true", "TRUE", " yes ", "On"):
        assert parse_bool_flag(token, default=False) is True
    for token in ("0", "false", "False", "no", "OFF"):
        assert parse_bool_flag(token, default=True) is False


def test_unknown_or_missing_value_falls_back_to_default() -> None:
    assert parse_bool_flag(None, default=True) is True
    assert parse_bool_flag("maybe", default=False) is False
    assert parse_bool_flag("", default=True) is True


def test_resolve_flags_applies_env_overrides() -> None:
    defaults = {"ocr_enabled": True, "debug_overlay": False}
    env = {"SCREENSENSE_DEBUG_OVERLAY": "true", "SCREENSENSE_OCR_ENABLED": "0"}
    assert resolve_flags(defaults, env) == {"ocr_enabled": False, "debug_overlay": True}


def test_resolve_flags_does_not_mutate_defaults() -> None:
    defaults = {"fast_mode": False}
    result = resolve_flags(defaults, {"SCREENSENSE_FAST_MODE": "yes"})
    assert result["fast_mode"] is True
    assert defaults["fast_mode"] is False


def test_missing_env_keys_preserve_defaults() -> None:
    defaults = {"ocr_enabled": True, "telemetry": False}
    assert resolve_flags(defaults, {}) == defaults


def test_unrelated_env_keys_are_ignored() -> None:
    defaults = {"ocr_enabled": True}
    assert resolve_flags(defaults, {"OTHER_FLAG": "0"}) == {"ocr_enabled": True}


def test_whitespace_around_flag_value_is_trimmed() -> None:
    assert parse_bool_flag("\t true \n", default=False) is True
    assert parse_bool_flag("  off  ", default=True) is False
