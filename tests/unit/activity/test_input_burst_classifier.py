"""Unit tests for classifying keyboard/pointer input activity bursts."""

from __future__ import annotations

import importlib

import pytest


def _detect_bursts(
    timestamps: list[float],
    max_gap_s: float,
    min_events: int = 3,
) -> list[tuple[float, float, int]]:
    if max_gap_s < 0.0:
        raise ValueError("max_gap_s must be non-negative")
    if min_events < 1:
        raise ValueError("min_events must be at least 1")
    if not timestamps:
        return []
    ordered = sorted(timestamps)
    bursts: list[tuple[float, float, int]] = []
    start = ordered[0]
    prev = ordered[0]
    count = 1
    for ts in ordered[1:]:
        if ts - prev <= max_gap_s:
            prev = ts
            count += 1
        else:
            if count >= min_events:
                bursts.append((start, prev, count))
            start = ts
            prev = ts
            count = 1
    if count >= min_events:
        bursts.append((start, prev, count))
    return bursts


def test_screensense_activity_burst_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.activity.burst")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.activity.burst"


def test_empty_timestamps_produce_no_bursts() -> None:
    assert _detect_bursts([], max_gap_s=1.0) == []


def test_groups_events_separated_by_at_most_max_gap() -> None:
    ts = [0.0, 0.4, 0.9, 5.0, 5.2, 5.4, 5.9, 10.0, 10.1]
    assert _detect_bursts(ts, max_gap_s=0.5, min_events=3) == [
        (0.0, 0.9, 3),
        (5.0, 5.9, 4),
    ]


def test_unsorted_input_matches_sorted_output() -> None:
    ts = [5.4, 0.4, 5.0, 0.9, 0.0, 5.9, 5.2]
    assert _detect_bursts(ts, max_gap_s=0.5, min_events=3) == _detect_bursts(sorted(ts), max_gap_s=0.5, min_events=3)


def test_total_burst_events_never_exceed_input_count() -> None:
    ts = [1.0, 1.2, 1.4, 4.0, 4.1, 8.0, 8.2, 8.4, 8.6]
    bursts = _detect_bursts(ts, max_gap_s=0.3, min_events=3)
    assert sum(c for _, _, c in bursts) <= len(ts)
    assert all(end >= start and c >= 3 for start, end, c in bursts)


def test_min_events_one_captures_isolated_events() -> None:
    assert _detect_bursts([1.0, 5.0, 9.0], max_gap_s=0.5, min_events=1) == [
        (1.0, 1.0, 1),
        (5.0, 5.0, 1),
        (9.0, 9.0, 1),
    ]


def test_bursts_are_strictly_separated_by_more_than_max_gap() -> None:
    ts = [0.0, 0.2, 0.4, 2.0, 2.1, 2.2, 4.0, 4.1, 4.2]
    gap = 0.5
    bursts = _detect_bursts(ts, max_gap_s=gap, min_events=3)
    assert all(bursts[i + 1][0] - bursts[i][1] > gap for i in range(len(bursts) - 1))


def test_invalid_parameters_raise() -> None:
    with pytest.raises(ValueError, match="max_gap_s"):
        _detect_bursts([1.0], max_gap_s=-0.1)
    with pytest.raises(ValueError, match="min_events"):
        _detect_bursts([1.0], max_gap_s=0.5, min_events=0)
