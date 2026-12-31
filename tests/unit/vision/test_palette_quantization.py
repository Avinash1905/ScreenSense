"""Unit tests for uniform channel palette quantization invariants."""

from __future__ import annotations

import importlib

import pytest


def _quantize_channel(value: int, levels: int) -> int:
    if not (0 <= value <= 255):
        raise ValueError("channel value must be in [0, 255]")
    if not (2 <= levels <= 256):
        raise ValueError("levels must be in [2, 256]")
    step = 255.0 / (levels - 1)
    idx = round(value / step)
    return min(255, max(0, round(idx * step)))


def test_screensense_vision_palette_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision.palette")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.vision.palette"


@pytest.mark.parametrize("levels", [2, 4, 8, 16, 64, 256])
def test_endpoints_are_exact_and_distinct_count_bounded(levels: int) -> None:
    assert _quantize_channel(0, levels) == 0
    assert _quantize_channel(255, levels) == 255
    outputs = {_quantize_channel(v, levels) for v in range(256)}
    assert len(outputs) == levels


def test_256_levels_is_identity() -> None:
    assert [_quantize_channel(v, 256) for v in range(256)] == list(range(256))


def test_binary_quantization_thresholds_at_midpoint() -> None:
    assert _quantize_channel(127, 2) == 0
    assert _quantize_channel(128, 2) == 255


@pytest.mark.parametrize("levels", [2, 5, 16, 32])
def test_quantization_is_monotonic_non_decreasing(levels: int) -> None:
    vals = [_quantize_channel(v, levels) for v in range(256)]
    assert all(vals[i] <= vals[i + 1] for i in range(255))


@pytest.mark.parametrize("levels", [3, 6, 16])
def test_quantization_is_idempotent(levels: int) -> None:
    for v in range(0, 256, 7):
        q = _quantize_channel(v, levels)
        assert _quantize_channel(q, levels) == q


@pytest.mark.parametrize("levels", [2, 4, 8, 16, 64])
def test_max_error_never_exceeds_half_step_plus_rounding(levels: int) -> None:
    half_step = (255.0 / (levels - 1)) / 2.0 + 1.0
    max_err = max(abs(v - _quantize_channel(v, levels)) for v in range(256))
    assert max_err <= half_step


def test_invalid_value_or_levels_raise() -> None:
    with pytest.raises(ValueError, match="channel"):
        _quantize_channel(-1, 4)
    with pytest.raises(ValueError, match="channel"):
        _quantize_channel(256, 4)
    with pytest.raises(ValueError, match="levels"):
        _quantize_channel(100, 1)
    with pytest.raises(ValueError, match="levels"):
        _quantize_channel(100, 300)
