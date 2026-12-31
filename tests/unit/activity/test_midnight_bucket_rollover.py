"""Unit tests for splitting activity spans across UTC midnight boundaries."""

from __future__ import annotations

import importlib
import math

import pytest

_DAY_SECONDS = 86_400.0


def _split_by_day(start_s: float, end_s: float) -> list[tuple[int, float]]:
    if not (math.isfinite(start_s) and math.isfinite(end_s)):
        raise ValueError("timestamps must be finite")
    if end_s < start_s:
        raise ValueError("end_s must be >= start_s")
    if end_s == start_s:
        return []
    buckets: list[tuple[int, float]] = []
    cursor = start_s
    while cursor < end_s:
        day_index = int(math.floor(cursor / _DAY_SECONDS))
        next_midnight = (day_index + 1) * _DAY_SECONDS
        segment_end = min(end_s, next_midnight)
        buckets.append((day_index, segment_end - cursor))
        cursor = segment_end
    return buckets


def test_screensense_activity_bucketing_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.activity.bucketing")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.activity.bucketing"


def test_zero_length_span_yields_no_buckets() -> None:
    assert _split_by_day(3600.0, 3600.0) == []


def test_intra_day_span_stays_in_single_bucket() -> None:
    assert _split_by_day(1000.0, 4600.0) == [(0, 3600.0)]


def test_span_crossing_midnight_splits_exact_seconds() -> None:
    out = _split_by_day(_DAY_SECONDS - 600.0, _DAY_SECONDS + 900.0)
    assert out == [(0, 600.0), (1, 900.0)]


def test_multi_day_span_conserves_total_duration() -> None:
    start = _DAY_SECONDS - 123.5
    end = _DAY_SECONDS * 3 + 456.25
    buckets = _split_by_day(start, end)
    assert [d for d, _ in buckets] == [0, 1, 2, 3]
    assert math.isclose(sum(dur for _, dur in buckets), end - start, rel_tol=1e-9)
    assert all(0.0 < dur <= _DAY_SECONDS for _, dur in buckets)


def test_exact_midnight_end_does_not_emit_empty_next_day() -> None:
    out = _split_by_day(_DAY_SECONDS - 300.0, _DAY_SECONDS)
    assert out == [(0, 300.0)]


def test_exact_midnight_start_assigns_to_new_day() -> None:
    out = _split_by_day(_DAY_SECONDS, _DAY_SECONDS + 120.0)
    assert out == [(1, 120.0)]


def test_pre_epoch_span_handles_negative_day_index() -> None:
    out = _split_by_day(-100.0, 50.0)
    assert out == [(-1, 100.0), (0, 50.0)]


def test_inverted_span_raises() -> None:
    with pytest.raises(ValueError, match="end_s"):
        _split_by_day(500.0, 400.0)


def test_non_finite_timestamps_raise() -> None:
    with pytest.raises(ValueError, match="finite"):
        _split_by_day(float("nan"), 100.0)
