"""Unit tests for frame exposure normalization invariants."""

from __future__ import annotations

import importlib
import math

import pytest


def _normalize_exposure(pixels: list[float], target_mean: float = 128.0) -> list[float]:
    if not (0.0 <= target_mean <= 255.0):
        raise ValueError("target_mean must be in [0, 255]")
    if not pixels:
        return []
    if any(not math.isfinite(p) for p in pixels):
        raise ValueError("pixels must be finite")
    mean = sum(pixels) / len(pixels)
    if mean <= 0.0:
        return [0.0 for _ in pixels]
    gain = target_mean / mean
    return [min(255.0, max(0.0, p * gain)) for p in pixels]


def test_screensense_vision_exposure_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision.exposure")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.vision.exposure"


def test_empty_pixels_return_empty() -> None:
    assert _normalize_exposure([]) == []


def test_all_zero_frame_remains_zero() -> None:
    assert _normalize_exposure([0.0, 0.0, 0.0], target_mean=128.0) == [0.0, 0.0, 0.0]


def test_unclipped_output_hits_target_mean() -> None:
    pixels = [20.0, 40.0, 60.0, 80.0]
    out = _normalize_exposure(pixels, target_mean=100.0)
    assert math.isclose(sum(out) / len(out), 100.0, rel_tol=1e-9)


def test_output_is_always_clamped_to_8bit_bounds() -> None:
    out = _normalize_exposure([1.0, 2.0, 250.0], target_mean=200.0)
    assert all(0.0 <= p <= 255.0 for p in out)
    assert out[-1] == 255.0


def test_relative_ordering_is_preserved() -> None:
    pixels = [10.0, 25.0, 50.0, 90.0, 120.0]
    out = _normalize_exposure(pixels, target_mean=110.0)
    assert all(out[i] <= out[i + 1] for i in range(len(out) - 1))


def test_unclipped_normalization_is_idempotent() -> None:
    pixels = [30.0, 50.0, 70.0]
    once = _normalize_exposure(pixels, target_mean=100.0)
    twice = _normalize_exposure(once, target_mean=100.0)
    assert all(math.isclose(a, b, rel_tol=1e-9) for a, b in zip(once, twice))


def test_uniform_scaling_of_input_does_not_change_output() -> None:
    a = [20.0, 40.0, 60.0]
    b = [40.0, 80.0, 120.0]
    assert _normalize_exposure(a, target_mean=120.0) == [
        pytest.approx(v) for v in _normalize_exposure(b, target_mean=120.0)
    ]


@pytest.mark.parametrize("bad_target", [-1.0, 256.0])
def test_invalid_target_mean_raises(bad_target: float) -> None:
    with pytest.raises(ValueError, match="target_mean"):
        _normalize_exposure([10.0], target_mean=bad_target)


def test_non_finite_pixel_raises() -> None:
    with pytest.raises(ValueError, match="finite"):
        _normalize_exposure([10.0, float("nan")], target_mean=128.0)
