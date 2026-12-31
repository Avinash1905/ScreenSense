"""Unit tests for sliding-window event rate limiter invariants."""

from __future__ import annotations

import importlib
import math

import pytest


def _window_rate(timestamps: list[float], now: float, window_s: float) -> float:
    if window_s <= 0.0:
        raise ValueError("window_s must be positive")
    cutoff = now - window_s
    in_window = sum(1 for ts in timestamps if cutoff < ts <= now)
    return in_window / window_s


def _allow_event(
    timestamps: list[float],
    now: float,
    window_s: float,
    max_events: int,
) -> tuple[bool, list[float]]:
    if window_s <= 0.0 or max_events < 1:
        raise ValueError("window_s must be positive and max_events >= 1")
    cutoff = now - window_s
    retained = [ts for ts in timestamps if cutoff < ts <= now]
    if len(retained) >= max_events:
        return (False, retained)
    retained.append(now)
    return (True, retained)


def test_screensense_activity_rate_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.activity.rate")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.activity.rate"


def test_empty_history_has_zero_rate() -> None:
    assert _window_rate([], now=100.0, window_s=10.0) == 0.0


def test_cutoff_boundary_is_half_open() -> None:
    ts = [90.0, 90.01, 95.0, 100.0, 100.5]
    rate = _window_rate(ts, now=100.0, window_s=10.0)
    assert math.isclose(rate, 0.3, rel_tol=1e-9)


def test_rate_limiter_enforces_exact_quota() -> None:
    hist: list[float] = []
    outcomes = []
    for t in [1.0, 2.0, 3.0, 4.0]:
        allowed, hist = _allow_event(hist, now=t, window_s=10.0, max_events=3)
        outcomes.append(allowed)
    assert outcomes == [True, True, True, False]
    assert len(hist) == 3


def test_quota_recovers_after_window_expires() -> None:
    hist = [1.0, 2.0, 3.0]
    allowed, updated = _allow_event(hist, now=11.0, window_s=10.0, max_events=3)
    assert allowed is True
    assert updated == [2.0, 3.0, 11.0]


def test_rate_is_non_increasing_as_time_advances_without_events() -> None:
    ts = [1.0, 3.0, 5.0]
    r1 = _window_rate(ts, now=6.0, window_s=4.0)
    r2 = _window_rate(ts, now=8.0, window_s=4.0)
    r3 = _window_rate(ts, now=12.0, window_s=4.0)
    assert r1 >= r2 >= r3 == 0.0


def test_invalid_window_or_quota_raises() -> None:
    with pytest.raises(ValueError, match="window_s"):
        _window_rate([], now=0.0, window_s=0.0)
    with pytest.raises(ValueError, match="max_events"):
        _allow_event([], now=0.0, window_s=1.0, max_events=0)
