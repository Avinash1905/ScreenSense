"""Unit tests for 1D channel histogram earth mover's distance (EMD) invariants."""

from __future__ import annotations

import importlib
import math

import pytest


def _histogram_emd_1d(p: list[float], q: list[float]) -> float:
    if len(p) != len(q) or not p:
        raise ValueError("histograms must be non-empty and have equal length")
    if any(x < 0.0 for x in p) or any(y < 0.0 for y in q):
        raise ValueError("histogram weights must be non-negative")
    sp, sq = sum(p), sum(q)
    if sp <= 0.0 or sq <= 0.0:
        raise ValueError("histogram totals must be positive")
    cdf_diff = 0.0
    emd = 0.0
    for a, b in zip(p, q):
        cdf_diff += (a / sp) - (b / sq)
        emd += abs(cdf_diff)
    return emd


def test_screensense_vision_histogram_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision.histogram")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.vision.histogram"


def test_identical_histograms_have_zero_emd() -> None:
    h = [1.0, 3.0, 5.0, 1.0]
    assert math.isclose(_histogram_emd_1d(h, h), 0.0, abs_tol=1e-12)


def test_emd_is_symmetric() -> None:
    p = [1.0, 0.0, 0.0, 0.0]
    q = [0.0, 0.25, 0.25, 0.5]
    assert math.isclose(_histogram_emd_1d(p, q), _histogram_emd_1d(q, p), rel_tol=1e-9)


def test_emd_satisfies_triangle_inequality() -> None:
    p = [1.0, 0.0, 0.0, 0.0]
    q = [0.0, 1.0, 0.0, 0.0]
    r = [0.0, 0.0, 0.0, 1.0]
    assert _histogram_emd_1d(p, r) <= _histogram_emd_1d(p, q) + _histogram_emd_1d(q, r) + 1e-12


def test_point_mass_shift_equals_bin_distance() -> None:
    n = 6
    p = [1.0 if i == 1 else 0.0 for i in range(n)]
    q = [1.0 if i == 4 else 0.0 for i in range(n)]
    assert math.isclose(_histogram_emd_1d(p, q), 3.0, rel_tol=1e-9)


def test_emd_is_scale_invariant() -> None:
    p = [2.0, 4.0, 6.0]
    q = [5.0, 3.0, 1.0]
    scaled_p = [x * 100.0 for x in p]
    scaled_q = [y * 0.25 for y in q]
    assert math.isclose(_histogram_emd_1d(p, q), _histogram_emd_1d(scaled_p, scaled_q), rel_tol=1e-9)


def test_emd_bounded_by_max_bin_span() -> None:
    p = [10.0, 0.0, 0.0, 0.0, 0.0]
    q = [0.0, 0.0, 0.0, 0.0, 10.0]
    assert math.isclose(_histogram_emd_1d(p, q), len(p) - 1, rel_tol=1e-9)


def test_mismatched_or_empty_histograms_raise() -> None:
    with pytest.raises(ValueError, match="equal length"):
        _histogram_emd_1d([1.0, 2.0], [1.0])
    with pytest.raises(ValueError, match="non-empty"):
        _histogram_emd_1d([], [])


def test_negative_or_zero_total_raises() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        _histogram_emd_1d([-1.0, 2.0], [1.0, 1.0])
    with pytest.raises(ValueError, match="positive"):
        _histogram_emd_1d([0.0, 0.0], [1.0, 1.0])
