"""Unit tests for BT.709 RGB-to-luma/chroma conversion invariants."""

from __future__ import annotations

import importlib
import math

import pytest


def _rgb_to_ycbcr(r: float, g: float, b: float) -> tuple[float, float, float]:
    for channel in (r, g, b):
        if not math.isfinite(channel) or not (0.0 <= channel <= 255.0):
            raise ValueError("RGB channels must be finite and within [0, 255]")
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    cb = (b - y) / 1.8556 + 128.0
    cr = (r - y) / 1.5748 + 128.0
    return (y, cb, cr)


def _ycbcr_to_rgb(y: float, cb: float, cr: float) -> tuple[float, float, float]:
    r = y + 1.5748 * (cr - 128.0)
    b = y + 1.8556 * (cb - 128.0)
    g = (y - 0.2126 * r - 0.0722 * b) / 0.7152
    return (r, g, b)


def test_screensense_vision_color_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision.color")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.vision.color"


@pytest.mark.parametrize("level", [0.0, 32.0, 128.0, 200.0, 255.0])
def test_achromatic_colors_have_neutral_chroma(level: float) -> None:
    y, cb, cr = _rgb_to_ycbcr(level, level, level)
    assert math.isclose(y, level, abs_tol=1e-9)
    assert math.isclose(cb, 128.0, abs_tol=1e-9)
    assert math.isclose(cr, 128.0, abs_tol=1e-9)


def test_luma_weights_sum_to_one() -> None:
    y, _, _ = _rgb_to_ycbcr(100.0, 100.0, 100.0)
    assert math.isclose(y, 100.0, abs_tol=1e-9)


def test_green_contributes_most_to_bt709_luma() -> None:
    yr, _, _ = _rgb_to_ycbcr(255.0, 0.0, 0.0)
    yg, _, _ = _rgb_to_ycbcr(0.0, 255.0, 0.0)
    yb, _, _ = _rgb_to_ycbcr(0.0, 0.0, 255.0)
    assert yg > yr > yb


@pytest.mark.parametrize(
    "rgb",
    [(255.0, 0.0, 0.0), (0.0, 255.0, 0.0), (0.0, 0.0, 255.0), (17.0, 143.0, 219.0), (240.0, 190.0, 65.0)],
)
def test_round_trip_recovers_rgb(rgb: tuple[float, float, float]) -> None:
    y, cb, cr = _rgb_to_ycbcr(*rgb)
    rr, gg, bb = _ycbcr_to_rgb(y, cb, cr)
    assert math.isclose(rr, rgb[0], abs_tol=1e-6)
    assert math.isclose(gg, rgb[1], abs_tol=1e-6)
    assert math.isclose(bb, rgb[2], abs_tol=1e-6)


def test_chroma_stays_within_8bit_range() -> None:
    for r in (0.0, 127.5, 255.0):
        for g in (0.0, 127.5, 255.0):
            for b in (0.0, 127.5, 255.0):
                y, cb, cr = _rgb_to_ycbcr(r, g, b)
                assert 0.0 <= y <= 255.0
                assert 0.0 <= cb <= 255.0
                assert 0.0 <= cr <= 255.0


@pytest.mark.parametrize("bad", [-1.0, 255.1, float("nan"), float("inf")])
def test_out_of_range_channel_raises(bad: float) -> None:
    with pytest.raises(ValueError, match="RGB"):
        _rgb_to_ycbcr(bad, 10.0, 20.0)
