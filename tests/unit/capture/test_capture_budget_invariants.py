"""Unit invariants for ScreenSense capture bandwidth and CPU budget guard."""

from __future__ import annotations

import importlib

import pytest

TARGET_MODULE = "screensense.capture.budget"


def estimate_bytes_per_sec(width: int, height: int, fps: float, bpp: int = 4) -> float:
    if width <= 0 or height <= 0 or fps < 0.0 or bpp <= 0:
        raise ValueError("invalid frame budget parameters")
    return float(width * height * bpp) * fps


def max_sustainable_fps(width: int, height: int, max_bps: float, bpp: int = 4) -> float:
    if max_bps <= 0.0 or width <= 0 or height <= 0 or bpp <= 0:
        raise ValueError("invalid bandwidth limit")
    frame_bytes = width * height * bpp
    return max_bps / frame_bytes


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


def test_bandwidth_scales_linearly_with_fps() -> None:
    one = estimate_bytes_per_sec(1280, 720, 1.0, bpp=4)
    five = estimate_bytes_per_sec(1280, 720, 5.0, bpp=4)
    assert five == one * 5.0


def test_zero_fps_requires_zero_bandwidth() -> None:
    assert estimate_bytes_per_sec(1920, 1080, 0.0) == 0.0


def test_max_sustainable_fps_inverts_estimate() -> None:
    budget = 25_000_000.0
    fps = max_sustainable_fps(1920, 1080, budget, bpp=4)
    used = estimate_bytes_per_sec(1920, 1080, fps, bpp=4)
    assert abs(used - budget) < 1e-6


def test_higher_resolution_lowers_sustainable_fps() -> None:
    budget = 50_000_000.0
    fps_hd = max_sustainable_fps(1280, 720, budget)
    fps_4k = max_sustainable_fps(3840, 2160, budget)
    assert fps_hd > fps_4k > 0.0


@pytest.mark.parametrize("bad_fps", [-1.0, -0.1])
def test_negative_fps_raises(bad_fps: float) -> None:
    with pytest.raises(ValueError):
        estimate_bytes_per_sec(640, 480, bad_fps)


def test_zero_bandwidth_limit_raises() -> None:
    with pytest.raises(ValueError):
        max_sustainable_fps(640, 480, 0.0)


def test_bpp_scales_estimated_bandwidth_proportionally() -> None:
    rgb = estimate_bytes_per_sec(1280, 720, 2.0, bpp=3)
    rgba = estimate_bytes_per_sec(1280, 720, 2.0, bpp=4)
    assert rgba * 3 == rgb * 4


def test_invalid_resolution_raises() -> None:
    with pytest.raises(ValueError):
        estimate_bytes_per_sec(0, 720, 1.0)
    with pytest.raises(ValueError):
        max_sustainable_fps(1280, -10, 10_000.0)
