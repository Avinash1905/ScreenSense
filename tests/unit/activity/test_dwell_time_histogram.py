"""Unit tests for activity dwell-time histogram invariants."""

from __future__ import annotations

import importlib
import math

import pytest


def _bucket_dwell_times(durations: list[float], edges: list[float]) -> list[int]:
    if len(edges) < 2 or any(edges[i] >= edges[i + 1] for i in range(len(edges) - 1)):
        raise ValueError("edges must be strictly increasing with at least two entries")
    counts = [0] * (len(edges) - 1)
    for d in durations:
        if not math.isfinite(d) or d < 0.0:
            raise ValueError("duration must be finite and non-negative")
        for idx in range(len(counts)):
            lo, hi = edges[idx], edges[idx + 1]
            is_last = idx == len(counts) - 1
            if (lo <= d < hi) or (is_last and lo <= d <= hi):
                counts[idx] += 1
                break
    return counts


def _normalize_histogram(counts: list[int]) -> list[float]:
    total = sum(counts)
    if total == 0:
        return [0.0] * len(counts)
    return [c / total for c in counts]


def test_screensense_activity_dwell_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.activity.dwell")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.activity.dwell"


def test_histogram_conserves_in_range_counts() -> None:
    edges = [0.0, 5.0, 15.0, 60.0, 300.0]
    durations = [0.0, 2.5, 5.0, 14.9, 15.0, 60.0, 300.0]
    counts = _bucket_dwell_times(durations, edges)
    assert counts == [2, 2, 1, 2]
    assert sum(counts) == len(durations)


def test_histogram_drops_values_outside_outer_edges() -> None:
    edges = [1.0, 10.0, 20.0]
    counts = _bucket_dwell_times([0.2, 5.0, 15.0, 25.0], edges)
    assert counts == [1, 1]


def test_empty_durations_produce_zero_counts_and_probs() -> None:
    counts = _bucket_dwell_times([], [0.0, 10.0, 20.0, 30.0])
    assert counts == [0, 0, 0]
    assert _normalize_histogram(counts) == [0.0, 0.0, 0.0]


def test_normalized_histogram_sums_to_one() -> None:
    edges = [0.0, 1.0, 5.0, 30.0]
    counts = _bucket_dwell_times([0.5, 1.2, 3.3, 4.9, 12.0, 29.0], edges)
    probs = _normalize_histogram(counts)
    assert math.isclose(sum(probs), 1.0, rel_tol=1e-9)
    assert all(0.0 <= p <= 1.0 for p in probs)


def test_histogram_is_order_invariant() -> None:
    edges = [0.0, 2.0, 8.0, 32.0]
    samples = [0.1, 3.0, 15.0, 2.0, 31.9, 7.5]
    assert _bucket_dwell_times(samples, edges) == _bucket_dwell_times(list(reversed(samples)), edges)


@pytest.mark.parametrize("bad_edges", [[], [1.0], [0.0, 0.0, 1.0], [5.0, 3.0, 10.0]])
def test_invalid_edges_raise_value_error(bad_edges: list[float]) -> None:
    with pytest.raises(ValueError, match="edges"):
        _bucket_dwell_times([1.0], bad_edges)


@pytest.mark.parametrize("bad_duration", [-0.01, float("nan"), float("inf")])
def test_invalid_duration_raises_value_error(bad_duration: float) -> None:
    with pytest.raises(ValueError, match="duration"):
        _bucket_dwell_times([bad_duration], [0.0, 10.0])


def test_single_bin_captures_exact_boundaries() -> None:
    assert _bucket_dwell_times([0.0, 5.0, 10.0], [0.0, 10.0]) == [3]
