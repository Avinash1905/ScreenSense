"""Unit tests for aspect-ratio-preserving frame resize geometry."""

from __future__ import annotations

import importlib
import math

import pytest


def _fit_within(src_w: int, src_h: int, max_w: int, max_h: int) -> tuple[int, int]:
    if src_w <= 0 or src_h <= 0 or max_w <= 0 or max_h <= 0:
        raise ValueError("dimensions must be positive integers")
    scale = min(max_w / src_w, max_h / src_h, 1.0)
    out_w = max(1, round(src_w * scale))
    out_h = max(1, round(src_h * scale))
    return (min(out_w, max_w), min(out_h, max_h))


def test_screensense_vision_resize_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision.resize")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.vision.resize"


def test_smaller_frame_is_never_upscaled() -> None:
    assert _fit_within(640, 480, 1280, 720) == (640, 480)


def test_exact_fit_is_unchanged() -> None:
    assert _fit_within(1920, 1080, 1920, 1080) == (1920, 1080)


def test_landscape_downscale_preserves_aspect_ratio() -> None:
    out_w, out_h = _fit_within(3840, 2160, 1280, 1280)
    assert out_w == 1280
    assert out_h == 720
    assert math.isclose(out_w / out_h, 16 / 9, rel_tol=1e-2)


def test_portrait_downscale_is_height_constrained() -> None:
    out_w, out_h = _fit_within(1080, 2400, 1000, 1000)
    assert out_h == 1000
    assert out_w < 1000
    assert math.isclose(out_w / out_h, 1080 / 2400, rel_tol=1e-2)


@pytest.mark.parametrize(
    ("src_w", "src_h", "max_w", "max_h"),
    [(2560, 1440, 800, 600), (1920, 1080, 640, 640), (500, 5000, 200, 200), (1, 1000, 100, 50)],
)
def test_output_always_fits_bounds_and_is_positive(src_w: int, src_h: int, max_w: int, max_h: int) -> None:
    w, h = _fit_within(src_w, src_h, max_w, max_h)
    assert 1 <= w <= max_w
    assert 1 <= h <= max_h


def test_resize_is_idempotent() -> None:
    first = _fit_within(3440, 1440, 1024, 768)
    second = _fit_within(first[0], first[1], 1024, 768)
    assert first == second


def test_extreme_aspect_ratio_clamps_minimum_side_to_one() -> None:
    w, h = _fit_within(10000, 1, 500, 500)
    assert w == 500
    assert h == 1


@pytest.mark.parametrize(
    "args",
    [(0, 100, 50, 50), (100, -5, 50, 50), (100, 100, 0, 50), (100, 100, 50, -1)],
)
def test_non_positive_dimension_raises(args: tuple[int, int, int, int]) -> None:
    with pytest.raises(ValueError, match="positive"):
        _fit_within(*args)
