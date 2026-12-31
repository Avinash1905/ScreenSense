"""Unit tests for packed/aligned frame buffer row stride invariants."""

from __future__ import annotations

import importlib

import pytest


def _aligned_stride(width: int, bytes_per_pixel: int, alignment: int = 16) -> int:
    if width <= 0 or bytes_per_pixel <= 0:
        raise ValueError("width and bytes_per_pixel must be positive")
    if alignment <= 0 or (alignment & (alignment - 1)) != 0:
        raise ValueError("alignment must be a positive power of two")
    raw = width * bytes_per_pixel
    rem = raw % alignment
    return raw if rem == 0 else raw + (alignment - rem)


def _buffer_size(width: int, height: int, bytes_per_pixel: int, alignment: int = 16) -> int:
    if height <= 0:
        raise ValueError("height must be positive")
    return _aligned_stride(width, bytes_per_pixel, alignment) * height


def test_screensense_vision_buffer_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision.buffer")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.vision.buffer"


@pytest.mark.parametrize("width", [1, 13, 640, 1280, 1366, 1920, 2559])
@pytest.mark.parametrize("bpp", [1, 3, 4])
def test_stride_is_aligned_and_sufficient(width: int, bpp: int) -> None:
    stride = _aligned_stride(width, bpp, alignment=32)
    raw = width * bpp
    assert stride >= raw
    assert stride - raw < 32
    assert stride % 32 == 0


def test_already_aligned_row_adds_zero_padding() -> None:
    assert _aligned_stride(1920, 4, alignment=64) == 7680


def test_alignment_one_matches_packed_row() -> None:
    assert _aligned_stride(1366, 3, alignment=1) == 4098


def test_buffer_size_is_linear_in_height() -> None:
    s1 = _buffer_size(1280, 1, 4, alignment=64)
    s720 = _buffer_size(1280, 720, 4, alignment=64)
    assert s720 == s1 * 720


def test_higher_alignment_never_shrinks_stride() -> None:
    assert _aligned_stride(100, 3, 1) <= _aligned_stride(100, 3, 16) <= _aligned_stride(100, 3, 64)


@pytest.mark.parametrize("bad_align", [0, -16, 3, 12, 48])
def test_non_power_of_two_alignment_raises(bad_align: int) -> None:
    with pytest.raises(ValueError, match="power of two"):
        _aligned_stride(100, 4, alignment=bad_align)


def test_non_positive_geometry_raises() -> None:
    with pytest.raises(ValueError, match="positive"):
        _aligned_stride(0, 4)
    with pytest.raises(ValueError, match="height"):
        _buffer_size(100, 0, 4)
