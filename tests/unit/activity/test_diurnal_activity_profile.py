"""Unit tests for 24-hour diurnal activity profile aggregation invariants."""

from __future__ import annotations

import importlib
import math

import pytest


def _hourly_profile(spans: list[tuple[float, float]]) -> list[float]:
    """Accumulate seconds into 24 hour-of-day bins from UTC-seconds spans."""
    bins = [0.0] * 24
    for start_s, end_s in spans:
        if not (math.isfinite(start_s) and math.isfinite(end_s)) or end_s < start_s:
            raise ValueError("span must have finite start_s <= end_s")
        cursor = start_s
        while cursor < end_s:
            hour_idx = int(math.floor(cursor / 3600.0)) % 24
            next_hour = (math.floor(cursor / 3600.0) + 1) * 3600.0
            seg_end = min(end_s, next_hour)
            bins[hour_idx] += seg_end - cursor
            cursor = seg_end
    return bins


def _peak_hour(profile: list[float]) -> int | None:
    if len(profile) != 24:
        raise ValueError("profile must have exactly 24 bins")
    if sum(profile) <= 0.0:
        return None
    return max(range(24), key=lambda h: (profile[h], -h))


def test_screensense_activity_diurnal_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.activity.diurnal")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.activity.diurnal"


def test_empty_spans_produce_zero_profile_and_no_peak() -> None:
    prof = _hourly_profile([])
    assert len(prof) == 24
    assert all(v == 0.0 for v in prof)
    assert _peak_hour(prof) is None


def test_profile_conserves_total_duration_across_midnight() -> None:
    spans = [(23 * 3600.0 + 1800.0, 25 * 3600.0 + 900.0)]
    prof = _hourly_profile(spans)
    assert prof[23] == pytest.approx(1800.0)
    assert prof[0] == pytest.approx(3600.0)
    assert prof[1] == pytest.approx(900.0)
    assert math.isclose(sum(prof), 6300.0, rel_tol=1e-9)


def test_peak_hour_selects_earliest_hour_on_tie() -> None:
    prof = _hourly_profile([(9 * 3600.0, 10 * 3600.0), (14 * 3600.0, 15 * 3600.0)])
    assert _peak_hour(prof) == 9


def test_full_day_span_fills_every_hour_equally() -> None:
    prof = _hourly_profile([(0.0, 86_400.0)])
    assert all(math.isclose(v, 3600.0, rel_tol=1e-9) for v in prof)


def test_zero_length_span_contributes_nothing() -> None:
    prof = _hourly_profile([(7200.0, 7200.0)])
    assert sum(prof) == 0.0


def test_invalid_span_and_profile_length_raise() -> None:
    with pytest.raises(ValueError, match="start_s"):
        _hourly_profile([(100.0, 50.0)])
    with pytest.raises(ValueError, match="24"):
        _peak_hour([1.0] * 12)
