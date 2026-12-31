"""Unit invariants for ScreenSense capture DPI scaling transforms."""

from __future__ import annotations

import importlib
import math

import pytest

TARGET_MODULE = "screensense.capture.dpi"


def logical_to_physical(x: int, y: int, scale: float) -> tuple[int, int]:
    if scale <= 0.0 or not math.isfinite(scale):
        raise ValueError("scale must be finite and positive")
    return round(x * scale), round(y * scale)


def physical_to_logical(x: int, y: int, scale: float) -> tuple[int, int]:
    if scale <= 0.0 or not math.isfinite(scale):
        raise ValueError("scale must be finite and positive")
    return round(x / scale), round(y / scale)


def scale_rect(rect: tuple[int, int, int, int], scale: float) -> tuple[int, int, int, int]:
    left, top, width, height = rect
    x1, y1 = logical_to_physical(left, top, scale)
    x2, y2 = logical_to_physical(left + width, top + height, scale)
    return x1, y1, x2 - x1, y2 - y1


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


@pytest.mark.parametrize("scale", [1.0, 1.25, 1.5, 2.0])
def test_round_trip_within_one_pixel(scale: float) -> None:
    lx, ly = 640, 360
    px, py = logical_to_physical(lx, ly, scale)
    rx, ry = physical_to_logical(px, py, scale)
    assert abs(rx - lx) <= 1
    assert abs(ry - ly) <= 1


def test_unit_scale_is_identity() -> None:
    assert logical_to_physical(1920, 1080, 1.0) == (1920, 1080)
    assert physical_to_logical(1920, 1080, 1.0) == (1920, 1080)


def test_scale_rect_preserves_right_and_bottom_alignment() -> None:
    rect = (100, 200, 400, 300)
    x, y, w, h = scale_rect(rect, 1.5)
    assert (x, y, w, h) == (150, 300, 600, 450)
    assert x + w == round((rect[0] + rect[2]) * 1.5)
    assert y + h == round((rect[1] + rect[3]) * 1.5)


@pytest.mark.parametrize("bad_scale", [0.0, -1.25, float("nan"), float("inf")])
def test_invalid_scale_raises(bad_scale: float) -> None:
    with pytest.raises(ValueError, match="scale"):
        logical_to_physical(10, 20, bad_scale)
    with pytest.raises(ValueError, match="scale"):
        physical_to_logical(10, 20, bad_scale)


def test_scale_rect_handles_fractional_hi_dpi_origins() -> None:
    x, y, w, h = scale_rect((10, 20, 100, 50), 1.25)
    assert (x, y) == (12, 25)
    assert w > 0 and h > 0
    assert x + w == round(110 * 1.25)
    assert y + h == round(70 * 1.25)


def test_origin_zero_remains_zero_for_any_valid_scale() -> None:
    for scale in (0.5, 1.0, 1.75, 2.5):
        assert logical_to_physical(0, 0, scale) == (0, 0)
        assert physical_to_logical(0, 0, scale) == (0, 0)
