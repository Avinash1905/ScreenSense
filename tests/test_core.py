"""Core configuration, event, and runtime invariant tests."""

from __future__ import annotations

import importlib

import pytest


def _load_optional(module_name: str):
    try:
        return importlib.import_module(module_name)
    except ImportError as exc:
        pytest.skip(f"Optional module {module_name} unavailable: {exc}")


def test_core_module_import_if_present() -> None:
    mod = _load_optional("screensense.core")
    assert mod is not None


def test_app_config_defaults() -> None:
    from screensense.api.app import API_PREFIX, AppConfig

    cfg = AppConfig()
    assert cfg.prefix == API_PREFIX
    assert cfg.port == 8765
    assert cfg.retention_days == 30
    assert cfg.rate_limit_requests > 0


def test_state_health_payload_fields(app_state) -> None:
    payload = app_state.health_payload()
    assert payload["status"] == "ok"
    assert payload["frame_count"] == 3
    assert payload["uptime_seconds"] >= 0.0
    assert isinstance(payload["capture_running"], bool)
    assert isinstance(payload["privacy_paused"], bool)
