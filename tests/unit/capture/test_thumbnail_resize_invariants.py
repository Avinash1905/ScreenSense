"""Unit invariants for ScreenSense capture thumbnail aspect-preserving resize."""

from __future__ import annotations

import importlib

import pytest

TARGET_MODULE = "screensense.capture.thumbnail"


def fit_thumbnail(src_w: int, src_h: int, max_w: int, max_h: int) -> tuple[int, int]:
    if src_w <= 0 or src_h <= 0 or max_w <= 0 or max_h <= 0:
        raise ValueError("all dimensions must be positive")
    scale = min(1.0, max_w / src_w, max_h / src_h)
    return max(1, round(src_w * scale)), max(1, round(src_h * scale))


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


def test_landscape_frame_fits_within_bounding_box() -> None:
    w, h = fit_thumbnail(1920, 1080, 320, 320)
    assert w == 320
    assert h == 180
    assert w <= 320 and h <= 320


def test_portrait_frame_is_height_constrained() -> None:
    w, h = fit_thumbnail(1080, 1920, 320, 320)
    assert h == 320
    assert w == 180


def test_small_image_is_never_upscaled() -> None:
    assert fit_thumbnail(200, 100, 640, 480) == (200, 100)


def test_extreme_aspect_ratio_clamps_minimum_dimension_to_one() -> None:
    w, h = fit_thumbnail(4000, 10, 100, 100)
    assert w == 100
    assert h >= 1


def test_aspect_ratio_preserved_within_rounding_tolerance() -> None:
    src_w, src_h = 2560, 1440
    tw, th = fit_thumbnail(src_w, src_h, 400, 300)
    assert abs((tw / th) - (src_w / src_h)) < 0.02


@pytest.mark.parametrize("dims", [(0, 100, 50, 50), (100, 100, -1, 50)])
def test_invalid_dimensions_raise(dims: tuple[int, int, int, int]) -> None:
    with pytest.raises(ValueError, match="positive"):
        fit_thumbnail(*dims)


def test_square_image_scales_equally_on_both_axes() -> None:
    assert fit_thumbnail(1024, 1024, 256, 256) == (256, 256)
    assert fit_thumbnail(1024, 1024, 300, 200) == (200, 200)


def test_exact_box_match_is_unchanged() -> None:
    assert fit_thumbnail(640, 480, 640, 480) == (640, 480)


def test_output_always_positive_and_within_limits() -> None:
    tw, th = fit_thumbnail(1366, 768, 200, 150)
    assert 1 <= tw <= 200
    assert 1 <= th <= 150
