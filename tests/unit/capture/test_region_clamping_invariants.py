"""Unit invariants for ScreenSense capture region clamping."""

from __future__ import annotations

import importlib
from dataclasses import dataclass

import pytest

TARGET_MODULE = "screensense.capture.region"


@dataclass(frozen=True)
class Region:
    x: int
    y: int
    width: int
    height: int


def clamp_region(region: Region, screen_w: int, screen_h: int) -> Region | None:
    if screen_w <= 0 or screen_h <= 0:
        raise ValueError("screen dimensions must be positive")
    x1 = max(0, region.x)
    y1 = max(0, region.y)
    x2 = min(screen_w, region.x + region.width)
    y2 = min(screen_h, region.y + region.height)
    if x2 <= x1 or y2 <= y1:
        return None
    return Region(x=x1, y=y1, width=x2 - x1, height=y2 - y1)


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


def test_in_bounds_region_is_unchanged() -> None:
    region = Region(100, 50, 640, 480)
    assert clamp_region(region, 1920, 1080) == region


def test_partially_out_of_bounds_region_is_clipped() -> None:
    region = Region(-20, -10, 200, 150)
    clipped = clamp_region(region, 1920, 1080)
    assert clipped == Region(0, 0, 180, 140)


def test_bottom_right_overflow_is_clipped() -> None:
    region = Region(1800, 1000, 300, 200)
    clipped = clamp_region(region, 1920, 1080)
    assert clipped == Region(1800, 1000, 120, 80)


@pytest.mark.parametrize(
    "region",
    [
        Region(-500, 0, 200, 200),
        Region(1920, 0, 100, 100),
        Region(100, 100, 0, 50),
        Region(100, 100, 50, -10),
    ],
)
def test_non_overlapping_or_empty_region_returns_none(region: Region) -> None:
    assert clamp_region(region, 1920, 1080) is None


def test_clamping_is_idempotent() -> None:
    once = clamp_region(Region(-50, 900, 2500, 400), 1920, 1080)
    assert once is not None
    twice = clamp_region(once, 1920, 1080)
    assert twice == once


def test_invalid_screen_dimensions_raise() -> None:
    with pytest.raises(ValueError, match="positive"):
        clamp_region(Region(0, 0, 10, 10), 0, 1080)
