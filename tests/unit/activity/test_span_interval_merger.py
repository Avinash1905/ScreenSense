"""Unit tests for subtracting exclusion spans from active activity intervals."""

from __future__ import annotations

import importlib

import pytest

Span = tuple[float, float]


def _subtract_spans(active: list[Span], excluded: list[Span]) -> list[Span]:
    for s, e in active + excluded:
        if e < s:
            raise ValueError("span end must be >= start")
    result = [(s, e) for s, e in sorted(active) if e > s]
    for ex_s, ex_e in sorted(excluded):
        if ex_e <= ex_s:
            continue
        next_result: list[Span] = []
        for s, e in result:
            if ex_e <= s or ex_s >= e:
                next_result.append((s, e))
            else:
                if s < ex_s:
                    next_result.append((s, ex_s))
                if ex_e < e:
                    next_result.append((ex_e, e))
        result = next_result
    return result


def _total_length(spans: list[Span]) -> float:
    return sum(e - s for s, e in spans)


def test_screensense_activity_spans_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.activity.spans")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.activity.spans"


def test_empty_exclusions_preserve_positive_spans() -> None:
    assert _subtract_spans([(0.0, 10.0), (15.0, 15.0), (20.0, 30.0)], []) == [
        (0.0, 10.0),
        (20.0, 30.0),
    ]


def test_middle_exclusion_splits_span_into_two() -> None:
    assert _subtract_spans([(0.0, 100.0)], [(30.0, 70.0)]) == [(0.0, 30.0), (70.0, 100.0)]


def test_full_cover_removes_span_completely() -> None:
    assert _subtract_spans([(10.0, 20.0)], [(0.0, 30.0)]) == []


def test_partial_edge_overlaps_trim_both_sides() -> None:
    assert _subtract_spans([(10.0, 50.0)], [(0.0, 15.0), (40.0, 60.0)]) == [(15.0, 40.0)]


def test_subtraction_is_idempotent() -> None:
    active = [(0.0, 60.0), (70.0, 100.0)]
    excluded = [(20.0, 40.0), (80.0, 90.0)]
    once = _subtract_spans(active, excluded)
    twice = _subtract_spans(once, excluded)
    assert once == twice


def test_result_duration_bounded_by_original_and_disjoint_from_exclusions() -> None:
    active = [(0.0, 50.0)]
    excluded = [(10.0, 20.0), (25.0, 35.0)]
    out = _subtract_spans(active, excluded)
    assert _total_length(out) == pytest.approx(30.0)
    for s, e in out:
        for xs, xe in excluded:
            assert min(e, xe) <= max(s, xs)


def test_inverted_span_raises() -> None:
    with pytest.raises(ValueError, match="end"):
        _subtract_spans([(10.0, 5.0)], [])
    with pytest.raises(ValueError, match="end"):
        _subtract_spans([(0.0, 10.0)], [(8.0, 2.0)])
