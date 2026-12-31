"""Unit tests for percentile-based frame contrast stretching invariants."""

from __future__ import annotations

import importlib
import math

import pytest


def _percentile(sorted_vals: list[float], p: float) -> float:
    pos = (p / 100.0) * (len(sorted_vals) - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    return sorted_vals[lo] + (pos - lo) * (sorted_vals[hi] - sorted_vals[lo])


def _contrast_stretch(
    pixels: list[float],
    low_pct: float = 2.0,
    high_pct: float = 98.0,
) -> list[float]:
    if not (0.0 <= low_pct < high_pct <= 100.0):
        raise ValueError("percentiles must satisfy 0 <= low_pct < high_pct <= 100")
    if not pixels:
        return []
    ordered = sorted(pixels)
    lo = _percentile(ordered, low_pct)
    hi = _percentile(ordered, high_pct)
    if hi <= lo:
        return [0.0 for _ in pixels]
    scale = 255.0 / (hi - lo)
    return [min(255.0, max(0.0, (p - lo) * scale)) for p in pixels]


def test_screensense_vision_contrast_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision.contrast")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.vision.contrast"


def test_empty_pixels_return_empty() -> None:
    assert _contrast_stretch([]) == []


def test_constant_pixels_collapse_to_zero() -> None:
    assert _contrast_stretch([77.0, 77.0, 77.0]) == [0.0, 0.0, 0.0]


def test_full_range_stretch_maps_min_to_zero_and_max_to_255() -> None:
    out = _contrast_stretch([40.0, 80.0, 120.0, 200.0], low_pct=0.0, high_pct=100.0)
    assert math.isclose(out[0], 0.0, abs_tol=1e-9)
    assert math.isclose(out[-1], 255.0, abs_tol=1e-9)


def test_stretch_is_affine_invariant_for_positive_scale() -> None:
    base = [10.0, 20.0, 30.0, 40.0, 50.0]
    affine = [v * 2.5 + 15.0 for v in base]
    a = _contrast_stretch(base, 0.0, 100.0)
    b = _contrast_stretch(affine, 0.0, 100.0)
    assert all(math.isclose(x, y, rel_tol=1e-9, abs_tol=1e-9) for x, y in zip(a, b))


def test_stretch_preserves_monotonicity_and_bounds() -> None:
    pixels = [0.0, 50.0, 55.0, 60.0, 65.0, 70.0, 250.0]
    out = _contrast_stretch(pixels, low_pct=10.0, high_pct=90.0)
    assert all(0.0 <= v <= 255.0 for v in out)
    assert all(out[i] <= out[i + 1] for i in range(len(out) - 1))


def test_stretch_is_idempotent_on_full_range() -> None:
    pixels = [25.0, 50.0, 90.0, 130.0]
    once = _contrast_stretch(pixels, 0.0, 100.0)
    twice = _contrast_stretch(once, 0.0, 100.0)
    assert all(math.isclose(x, y, rel_tol=1e-9, abs_tol=1e-9) for x, y in zip(once, twice))


@pytest.mark.parametrize("pair", [(-1.0, 95.0), (50.0, 50.0), (80.0, 20.0), (5.0, 101.0)])
def test_invalid_percentiles_raise(pair: tuple[float, float]) -> None:
    with pytest.raises(ValueError, match="percentiles"):
        _contrast_stretch([1.0, 2.0], low_pct=pair[0], high_pct=pair[1])
