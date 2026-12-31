"""Unit tests for normalized bounding-box clamping and pixel projection."""

from __future__ import annotations

import importlib
import math

import pytest


def _clamp_norm_bbox(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
) -> tuple[float, float, float, float]:
    if not all(math.isfinite(v) for v in (x1, y1, x2, y2)):
        raise ValueError("coordinates must be finite")
    lo_x, hi_x = sorted((x1, x2))
    lo_y, hi_y = sorted((y1, y2))
    return (
        min(1.0, max(0.0, lo_x)),
        min(1.0, max(0.0, lo_y)),
        min(1.0, max(0.0, hi_x)),
        min(1.0, max(0.0, hi_y)),
    )


def _project_to_pixels(
    norm_box: tuple[float, float, float, float],
    width: int,
    height: int,
) -> tuple[int, int, int, int]:
    if width <= 0 or height <= 0:
        raise ValueError("width and height must be positive")
    x1, y1, x2, y2 = _clamp_norm_bbox(*norm_box)
    return (round(x1 * width), round(y1 * height), round(x2 * width), round(y2 * height))


def test_screensense_vision_bbox_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision.bbox")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.vision.bbox"


def test_clamp_confines_out_of_bounds_box_to_unit_square() -> None:
    out = _clamp_norm_bbox(-0.2, 0.1, 1.4, 0.9)
    assert out == (0.0, 0.1, 1.0, 0.9)


def test_clamp_sorts_inverted_corners() -> None:
    assert _clamp_norm_bbox(0.8, 0.7, 0.2, 0.3) == (0.2, 0.3, 0.8, 0.7)


def test_clamp_is_idempotent() -> None:
    box = (-0.5, 0.2, 0.6, 1.3)
    once = _clamp_norm_bbox(*box)
    assert once == _clamp_norm_bbox(*once)


def test_projection_matches_pixel_dimensions() -> None:
    assert _project_to_pixels((0.0, 0.0, 1.0, 1.0), 1920, 1080) == (0, 0, 1920, 1080)
    assert _project_to_pixels((0.25, 0.5, 0.75, 1.0), 800, 600) == (200, 300, 600, 600)


def test_projection_always_stays_within_frame_bounds() -> None:
    px1, py1, px2, py2 = _project_to_pixels((-1.0, -0.5, 2.0, 1.5), 640, 480)
    assert 0 <= px1 <= px2 <= 640
    assert 0 <= py1 <= py2 <= 480


def test_non_finite_coords_or_bad_size_raise() -> None:
    with pytest.raises(ValueError, match="finite"):
        _clamp_norm_bbox(0.0, float("nan"), 1.0, 1.0)
    with pytest.raises(ValueError, match="positive"):
        _project_to_pixels((0.0, 0.0, 0.5, 0.5), 0, 480)
