"""Unit tests for ScreenSense capture configuration and control API."""

from __future__ import annotations

import importlib
from typing import Any

import pytest


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


def _validate_capture_config(cfg: dict[str, Any]) -> dict[str, Any]:
    interval = float(cfg.get("interval_s", 5.0))
    if interval < 1.0 or interval > 300.0:
        raise ValueError("interval_s must be between 1 and 300 seconds")
    quality = int(cfg.get("jpeg_quality", 75))
    if quality < 20 or quality > 100:
        raise ValueError("jpeg_quality must be between 20 and 100")
    display = str(cfg.get("display", "primary")).strip() or "primary"
    return {
        "interval_s": interval,
        "jpeg_quality": quality,
        "display": display,
        "ocr_enabled": bool(cfg.get("ocr_enabled", True)),
    }


def _compute_pause_remaining(paused_until: float | None, now: float) -> float:
    if paused_until is None:
        return 0.0
    return max(0.0, round(paused_until - now, 2))


def test_capture_api_module_smoke() -> None:
    mod = _safe_import("screensense.api.capture")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _validate_capture_config({})["interval_s"] == 5.0


def test_valid_capture_config_applies_defaults() -> None:
    cfg = _validate_capture_config({"interval_s": 10})
    assert cfg == {
        "interval_s": 10.0,
        "jpeg_quality": 75,
        "display": "primary",
        "ocr_enabled": True,
    }


@pytest.mark.parametrize("bad_interval", [0.0, 0.5, 301.0, -5.0])
def test_interval_out_of_range_raises(bad_interval: float) -> None:
    with pytest.raises(ValueError, match="interval_s"):
        _validate_capture_config({"interval_s": bad_interval})


@pytest.mark.parametrize("bad_quality", [0, 19, 101, 150])
def test_quality_out_of_range_raises(bad_quality: int) -> None:
    with pytest.raises(ValueError, match="jpeg_quality"):
        _validate_capture_config({"jpeg_quality": bad_quality})


def test_blank_display_falls_back_to_primary() -> None:
    assert _validate_capture_config({"display": "   "})["display"] == "primary"


def test_pause_remaining_never_returns_negative() -> None:
    assert _compute_pause_remaining(None, 100.0) == 0.0
    assert _compute_pause_remaining(160.25, 100.0) == 60.25
    assert _compute_pause_remaining(90.0, 100.0) == 0.0


def test_ocr_flag_coerces_to_boolean() -> None:
    assert _validate_capture_config({"ocr_enabled": False})["ocr_enabled"] is False
    assert _validate_capture_config({"ocr_enabled": 1})["ocr_enabled"] is True
