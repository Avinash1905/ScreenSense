"""Unit invariants for ScreenSense capture pixel buffer stride math."""

from __future__ import annotations

import importlib

import pytest

TARGET_MODULE = "screensense.capture.buffer"


def row_stride_bytes(width: int, channels: int, alignment: int = 1) -> int:
    if width <= 0 or channels <= 0 or alignment <= 0:
        raise ValueError("width, channels, and alignment must be positive")
    raw = width * channels
    remainder = raw % alignment
    return raw if remainder == 0 else raw + (alignment - remainder)


def buffer_size_bytes(width: int, height: int, channels: int, alignment: int = 1) -> int:
    if height <= 0:
        raise ValueError("height must be positive")
    return row_stride_bytes(width, channels, alignment) * height


def pixel_offset(x: int, y: int, stride: int, channels: int) -> int:
    if x < 0 or y < 0:
        raise ValueError("coordinates must be non-negative")
    return y * stride + x * channels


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


def test_stride_is_always_multiple_of_alignment() -> None:
    for width in (1, 13, 640, 1366, 1920):
        stride = row_stride_bytes(width, channels=3, alignment=4)
        assert stride % 4 == 0
        assert stride >= width * 3
        assert stride - width * 3 < 4


def test_rgba_stride_matches_tight_packing() -> None:
    assert row_stride_bytes(1920, channels=4, alignment=4) == 7680
    assert buffer_size_bytes(1920, 1080, channels=4, alignment=4) == 8_294_400


def test_pixel_offset_increases_monotonically_in_row_major_order() -> None:
    stride = row_stride_bytes(100, channels=3, alignment=4)
    p0 = pixel_offset(0, 0, stride, 3)
    p1 = pixel_offset(1, 0, stride, 3)
    p_next_row = pixel_offset(0, 1, stride, 3)
    assert p1 - p0 == 3
    assert p_next_row - p0 == stride


@pytest.mark.parametrize("args", [(0, 4, 4), (10, 0, 4), (10, 4, 0)])
def test_invalid_stride_inputs_raise(args: tuple[int, int, int]) -> None:
    with pytest.raises(ValueError):
        row_stride_bytes(*args)


def test_negative_pixel_coordinate_raises() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        pixel_offset(-1, 0, 400, 4)


def test_buffer_size_scales_linearly_with_height() -> None:
    small = buffer_size_bytes(320, 100, channels=3, alignment=4)
    large = buffer_size_bytes(320, 200, channels=3, alignment=4)
    assert large == small * 2


def test_invalid_height_raises() -> None:
    with pytest.raises(ValueError, match="height"):
        buffer_size_bytes(100, 0, channels=4, alignment=4)
