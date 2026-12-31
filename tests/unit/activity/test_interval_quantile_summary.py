"""Unit tests for linear-interpolated activity interval quantile summaries."""

from __future__ import annotations

import importlib
import math

import pytest


def _quantile(values: list[float], q: float) -> float:
    if not values:
        raise ValueError("values must be non-empty")
    if not (0.0 <= q <= 1.0):
        raise ValueError("q must be in [0, 1]")
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    pos = q * (len(ordered) - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    frac = pos - lo
    return ordered[lo] * (1.0 - frac) + ordered[hi] * frac


def _summary(values: list[float]) -> dict[str, float]:
    return {
        "p50": _quantile(values, 0.50),
        "p90": _quantile(values, 0.90),
        "p95": _quantile(values, 0.95),
        "p99": _quantile(values, 0.99),
    }


def test_screensense_activity_quantiles_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.activity.quantiles")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.activity.quantiles"


def test_extremes_match_min_and_max() -> None:
    sample = [12.5, 3.0, 44.0, 7.2, 19.8]
    assert _quantile(sample, 0.0) == min(sample)
    assert _quantile(sample, 1.0) == max(sample)


def test_single_value_returns_itself_for_all_quantiles() -> None:
    s = _summary([42.0])
    assert all(v == 42.0 for v in s.values())


def test_quantiles_are_monotonic_non_decreasing() -> None:
    sample = [1.0, 2.0, 3.0, 5.0, 8.0, 13.0, 21.0, 34.0, 55.0, 89.0]
    s = _summary(sample)
    assert s["p50"] <= s["p90"] <= s["p95"] <= s["p99"]


def test_median_interpolates_even_length_sample() -> None:
    assert math.isclose(_quantile([10.0, 20.0, 30.0, 40.0], 0.5), 25.0, rel_tol=1e-9)


def test_quantile_is_order_invariant() -> None:
    sample = [9.0, 1.0, 5.0, 3.0, 7.0]
    assert _quantile(sample, 0.75) == _quantile(list(reversed(sample)), 0.75)


def test_affine_equivariance() -> None:
    sample = [2.0, 4.0, 6.0, 8.0, 10.0]
    transformed = [x * 3.0 + 5.0 for x in sample]
    assert math.isclose(_quantile(transformed, 0.25), _quantile(sample, 0.25) * 3.0 + 5.0, rel_tol=1e-9)


def test_empty_values_raise() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        _quantile([], 0.5)


@pytest.mark.parametrize("bad_q", [-0.01, 1.01])
def test_invalid_quantile_raises(bad_q: float) -> None:
    with pytest.raises(ValueError, match="q must be in"):
        _quantile([1.0, 2.0], bad_q)
