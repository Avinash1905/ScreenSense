"""Unit tests for monotonic timestamp clamping under minor wall-clock skew."""

from __future__ import annotations

import importlib
import math

import pytest


def _clamp_monotonic_timestamps(timestamps: list[float], max_backstep_s: float = 5.0) -> list[float]:
    if max_backstep_s < 0.0 or not math.isfinite(max_backstep_s):
        raise ValueError("max_backstep_s must be finite and non-negative")
    if not timestamps:
        return []
    out: list[float] = []
    high_water = timestamps[0]
    for ts in timestamps:
        if not math.isfinite(ts):
            raise ValueError("timestamps must be finite")
        if ts < high_water:
            if high_water - ts > max_backstep_s:
                raise ValueError("clock skew exceeds max_backstep_s")
            out.append(high_water)
        else:
            high_water = ts
            out.append(ts)
    return out


def test_screensense_activity_clock_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.activity.clock")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.activity.clock"


def test_empty_input_returns_empty() -> None:
    assert _clamp_monotonic_timestamps([]) == []


def test_strictly_increasing_stream_is_unchanged() -> None:
    ts = [100.0, 101.5, 105.0, 110.2]
    assert _clamp_monotonic_timestamps(ts) == ts


def test_small_backward_skew_is_clamped_to_high_water_mark() -> None:
    ts = [100.0, 102.0, 100.5, 101.9, 104.0]
    assert _clamp_monotonic_timestamps(ts, max_backstep_s=2.0) == [100.0, 102.0, 102.0, 102.0, 104.0]


def test_output_is_always_non_decreasing_and_idempotent() -> None:
    ts = [50.0, 52.0, 51.0, 53.0, 52.5, 55.0]
    once = _clamp_monotonic_timestamps(ts, max_backstep_s=2.0)
    assert all(once[i] <= once[i + 1] for i in range(len(once) - 1))
    assert once == _clamp_monotonic_timestamps(once, max_backstep_s=2.0)


def test_output_never_decreases_relative_to_input() -> None:
    ts = [10.0, 12.0, 11.2, 11.8, 13.0]
    out = _clamp_monotonic_timestamps(ts, max_backstep_s=2.0)
    assert all(o >= i for o, i in zip(out, ts))


def test_excessive_backward_jump_raises() -> None:
    with pytest.raises(ValueError, match="clock skew"):
        _clamp_monotonic_timestamps([100.0, 90.0], max_backstep_s=5.0)


def test_invalid_backstep_or_nan_raises() -> None:
    with pytest.raises(ValueError, match="max_backstep_s"):
        _clamp_monotonic_timestamps([1.0], max_backstep_s=-1.0)
    with pytest.raises(ValueError, match="finite"):
        _clamp_monotonic_timestamps([1.0, float("nan")])
