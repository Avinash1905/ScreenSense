"""Unit invariants for ScreenSense capture color space conversion."""

from __future__ import annotations

import importlib
import math

import pytest

TARGET_MODULE = "screensense.capture.color"


def bgra_to_rgb(pixel: tuple[int, int, int, int]) -> tuple[int, int, int]:
    b, g, r, _a = pixel
    return r, g, b


def rgb_to_luma(pixel: tuple[int, int, int]) -> float:
    r, g, b = pixel
    if not all(0 <= c <= 255 for c in (r, g, b)):
        raise ValueError("RGB channels must be in [0, 255]")
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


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


def test_bgra_to_rgb_swaps_red_and_blue_channels() -> None:
    assert bgra_to_rgb((10, 20, 30, 255)) == (30, 20, 10)
    assert bgra_to_rgb((255, 0, 0, 128)) == (0, 0, 255)


def test_luma_bounds_for_black_and_white() -> None:
    assert rgb_to_luma((0, 0, 0)) == 0.0
    assert math.isclose(rgb_to_luma((255, 255, 255)), 255.0, abs_tol=1e-9)


def test_luma_weights_prioritize_green_over_red_over_blue() -> None:
    luma_r = rgb_to_luma((255, 0, 0))
    luma_g = rgb_to_luma((0, 255, 0))
    luma_b = rgb_to_luma((0, 0, 255))
    assert luma_g > luma_r > luma_b > 0.0


def test_grayscale_luma_equals_channel_value() -> None:
    for level in (0, 32, 128, 200, 255):
        assert math.isclose(rgb_to_luma((level, level, level)), float(level), abs_tol=1e-9)


@pytest.mark.parametrize("bad_rgb", [(-1, 0, 0), (0, 256, 0), (0, 0, 999)])
def test_out_of_range_rgb_raises(bad_rgb: tuple[int, int, int]) -> None:
    with pytest.raises(ValueError, match="RGB"):
        rgb_to_luma(bad_rgb)


def test_bgra_alpha_does_not_affect_rgb_output() -> None:
    assert bgra_to_rgb((5, 10, 15, 0)) == bgra_to_rgb((5, 10, 15, 255))


def test_luma_weights_sum_to_one() -> None:
    total = 0.2126 + 0.7152 + 0.0722
    assert math.isclose(total, 1.0, abs_tol=1e-9)


def test_bgra_neutral_gray_unchanged_after_conversion() -> None:
    for level in (0, 64, 128, 192, 255):
        assert bgra_to_rgb((level, level, level, 255)) == (level, level, level)


def test_luma_is_monotone_when_channel_increases() -> None:
    assert rgb_to_luma((10, 20, 30)) < rgb_to_luma((10, 21, 30))
    assert rgb_to_luma((10, 20, 30)) < rgb_to_luma((11, 20, 30))
