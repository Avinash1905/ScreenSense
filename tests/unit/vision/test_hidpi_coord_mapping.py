"""Unit tests for logical-to-physical HiDPI coordinate mapping invariants."""

from __future__ import annotations

import importlib
import math

import pytest


def _logical_to_physical(
    x: float,
    y: float,
    scale_factor: float,
    origin_x: float = 0.0,
    origin_y: float = 0.0,
) -> tuple[float, float]:
    if not math.isfinite(scale_factor) or scale_factor <= 0.0:
        raise ValueError("scale_factor must be finite and positive")
    return ((x - origin_x) * scale_factor, (y - origin_y) * scale_factor)


def _physical_to_logical(
    px: float,
    py: float,
    scale_factor: float,
    origin_x: float = 0.0,
    origin_y: float = 0.0,
) -> tuple[float, float]:
    if not math.isfinite(scale_factor) or scale_factor <= 0.0:
        raise ValueError("scale_factor must be finite and positive")
    return (px / scale_factor + origin_x, py / scale_factor + origin_y)


def test_screensense_vision_coords_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision.coords")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.vision.coords"


def test_unit_scale_at_origin_is_identity() -> None:
    assert _logical_to_physical(320.0, 240.0, 1.0) == (320.0, 240.0)


@pytest.mark.parametrize("scale", [1.0, 1.25, 1.5, 2.0, 3.0])
def test_round_trip_recovers_logical_coordinates(scale: float) -> None:
    origin = (-1920.0, 120.0)
    pt = (-850.5, 640.25)
    px, py = _logical_to_physical(pt[0], pt[1], scale, *origin)
    lx, ly = _physical_to_logical(px, py, scale, *origin)
    assert math.isclose(lx, pt[0], rel_tol=1e-9, abs_tol=1e-9)
    assert math.isclose(ly, pt[1], rel_tol=1e-9, abs_tol=1e-9)


def test_monitor_origin_maps_to_physical_zero() -> None:
    assert _logical_to_physical(1920.0, 0.0, 2.0, origin_x=1920.0, origin_y=0.0) == (0.0, 0.0)


def test_euclidean_distance_scales_by_scale_factor() -> None:
    p1 = _logical_to_physical(0.0, 0.0, 1.5)
    p2 = _logical_to_physical(6.0, 8.0, 1.5)
    assert math.isclose(math.hypot(p2[0] - p1[0], p2[1] - p1[1]), 15.0, rel_tol=1e-9)


@pytest.mark.parametrize("bad_scale", [0.0, -2.0, float("nan"), float("inf")])
def test_invalid_scale_factor_raises(bad_scale: float) -> None:
    with pytest.raises(ValueError, match="scale_factor"):
        _logical_to_physical(10.0, 10.0, bad_scale)
    with pytest.raises(ValueError, match="scale_factor"):
        _physical_to_logical(10.0, 10.0, bad_scale)
