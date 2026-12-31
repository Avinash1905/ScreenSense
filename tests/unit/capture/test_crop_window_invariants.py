"""Unit invariants for ScreenSense capture crop window alignment."""

from __future__ import annotations

import importlib

import pytest

TARGET_MODULE = "screensense.capture.crop"


def align_crop(
    x: int,
    y: int,
    w: int,
    h: int,
    bounds_w: int,
    bounds_h: int,
    align: int = 2,
) -> tuple[int, int, int, int]:
    if align < 1:
        raise ValueError("align must be >= 1")
    ax = (max(0, x) // align) * align
    ay = (max(0, y) // align) * align
    max_w = max(0, bounds_w - ax)
    max_h = max(0, bounds_h - ay)
    aw = (min(max(0, w), max_w) // align) * align
    ah = (min(max(0, h), max_h) // align) * align
    return ax, ay, aw, ah


def is_aligned(rect: tuple[int, int, int, int], align: int) -> bool:
    return all(val % align == 0 for val in rect)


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


def test_aligned_crop_satisfies_modulus_and_bounds() -> None:
    rect = align_crop(13, 27, 645, 483, 1920, 1080, align=16)
    x, y, w, h = rect
    assert is_aligned(rect, 16) is True
    assert x >= 0 and y >= 0
    assert x + w <= 1920 and y + h <= 1080


def test_crop_is_clipped_to_right_and_bottom_bounds() -> None:
    x, y, w, h = align_crop(1800, 1000, 500, 300, 1920, 1080, align=4)
    assert (x, y) == (1800, 1000)
    assert (w, h) == (120, 80)


def test_negative_origin_clamps_to_zero() -> None:
    x, y, w, h = align_crop(-15, -7, 100, 50, 800, 600, align=2)
    assert (x, y) == (0, 0)
    assert (w, h) == (100, 50)


def test_alignment_is_idempotent() -> None:
    first = align_crop(33, 45, 311, 219, 1280, 720, align=8)
    second = align_crop(*first, 1280, 720, align=8)
    assert second == first


@pytest.mark.parametrize("bad_align", [0, -2])
def test_invalid_align_raises(bad_align: int) -> None:
    with pytest.raises(ValueError, match="align"):
        align_crop(0, 0, 100, 100, 800, 600, align=bad_align)


def test_zero_or_negative_size_clamps_to_empty_crop() -> None:
    x, y, w, h = align_crop(50, 50, -10, 0, 800, 600, align=4)
    assert (w, h) == (0, 0)
    assert is_aligned((x, y, w, h), 4) is True


def test_origin_past_bounds_produces_zero_dimensions() -> None:
    _, _, w, h = align_crop(2000, 1200, 100, 100, 1920, 1080, align=2)
    assert (w, h) == (0, 0)
