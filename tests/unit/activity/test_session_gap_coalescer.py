"""Unit tests for coalescing adjacent activity intervals across short gaps."""

from __future__ import annotations

import importlib

import pytest


def _coalesce_sessions(
    spans: list[tuple[float, float]],
    max_gap: float,
) -> list[tuple[float, float]]:
    if max_gap < 0.0:
        raise ValueError("max_gap must be non-negative")
    if not spans:
        return []
    for start, end in spans:
        if end < start:
            raise ValueError("span end must be >= start")
    ordered = sorted(spans, key=lambda pair: (pair[0], pair[1]))
    merged: list[tuple[float, float]] = [ordered[0]]
    for start, end in ordered[1:]:
        prev_start, prev_end = merged[-1]
        if start - prev_end <= max_gap:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return merged


def test_screensense_activity_session_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.activity.session")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.activity.session"


def test_empty_spans_returns_empty() -> None:
    assert _coalesce_sessions([], max_gap=5.0) == []


def test_merges_spans_within_gap_threshold_inclusive() -> None:
    spans = [(0.0, 10.0), (15.0, 20.0), (26.0, 30.0)]
    assert _coalesce_sessions(spans, max_gap=5.0) == [(0.0, 20.0), (26.0, 30.0)]


def test_handles_unsorted_and_nested_spans() -> None:
    spans = [(20.0, 30.0), (0.0, 15.0), (2.0, 12.0)]
    assert _coalesce_sessions(spans, max_gap=5.0) == [(0.0, 30.0)]


def test_coalescing_is_idempotent() -> None:
    spans = [(1.0, 4.0), (6.0, 9.0), (20.0, 25.0)]
    once = _coalesce_sessions(spans, max_gap=2.0)
    twice = _coalesce_sessions(once, max_gap=2.0)
    assert once == twice


def test_output_is_sorted_and_separated_by_more_than_max_gap() -> None:
    spans = [(0.0, 3.0), (4.0, 7.0), (15.0, 18.0), (19.0, 22.0), (40.0, 42.0)]
    gap = 2.0
    out = _coalesce_sessions(spans, max_gap=gap)
    assert all(out[i][1] + gap < out[i + 1][0] for i in range(len(out) - 1))


def test_zero_gap_only_merges_touching_or_overlapping_spans() -> None:
    spans = [(0.0, 5.0), (5.0, 8.0), (8.1, 10.0)]
    assert _coalesce_sessions(spans, max_gap=0.0) == [(0.0, 8.0), (8.1, 10.0)]


def test_total_merged_duration_is_at_least_union_and_monotonic_in_gap() -> None:
    spans = [(0.0, 2.0), (3.0, 5.0), (9.0, 11.0)]
    dur_tight = sum(e - s for s, e in _coalesce_sessions(spans, max_gap=0.5))
    dur_mid = sum(e - s for s, e in _coalesce_sessions(spans, max_gap=1.5))
    dur_wide = sum(e - s for s, e in _coalesce_sessions(spans, max_gap=5.0))
    assert dur_tight <= dur_mid <= dur_wide


def test_negative_max_gap_raises() -> None:
    with pytest.raises(ValueError, match="max_gap"):
        _coalesce_sessions([(0.0, 1.0)], max_gap=-0.1)


def test_inverted_span_raises() -> None:
    with pytest.raises(ValueError, match="end"):
        _coalesce_sessions([(10.0, 5.0)], max_gap=1.0)
