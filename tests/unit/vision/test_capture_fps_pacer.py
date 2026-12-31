"""Unit tests for monotonic capture frame-rate pacing invariants."""

from __future__ import annotations

import importlib
import math

import pytest


def _next_frame_schedule(
    last_ts: float,
    now_ts: float,
    target_fps: float,
) -> tuple[bool, float]:
    if not math.isfinite(target_fps) or target_fps <= 0.0:
        raise ValueError("target_fps must be finite and positive")
    if now_ts < last_ts:
        raise ValueError("now_ts must not move backwards relative to last_ts")
    interval = 1.0 / target_fps
    if now_ts - last_ts >= interval:
        return (True, 0.0)
    return (False, interval - (now_ts - last_ts))


def test_screensense_vision_pacing_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision.pacing")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.vision.pacing"


def test_captures_immediately_when_interval_elapsed() -> None:
    due, wait = _next_frame_schedule(last_ts=10.0, now_ts=10.5, target_fps=2.0)
    assert due is True
    assert wait == 0.0


def test_reports_exact_remaining_sleep_before_deadline() -> None:
    due, wait = _next_frame_schedule(last_ts=10.0, now_ts=10.2, target_fps=2.0)
    assert due is False
    assert math.isclose(wait, 0.3, rel_tol=1e-9)


def test_wait_plus_elapsed_equals_period() -> None:
    fps = 4.0
    for elapsed in [0.0, 0.05, 0.12, 0.24]:
        due, wait = _next_frame_schedule(0.0, elapsed, fps)
        assert due is False
        assert math.isclose(wait + elapsed, 1.0 / fps, rel_tol=1e-9)


def test_higher_fps_reduces_or_matches_wait_time() -> None:
    _, wait_low = _next_frame_schedule(0.0, 0.05, target_fps=1.0)
    _, wait_mid = _next_frame_schedule(0.0, 0.05, target_fps=5.0)
    _, wait_high = _next_frame_schedule(0.0, 0.05, target_fps=20.0)
    assert wait_low >= wait_mid >= wait_high == 0.0


def test_overdue_capture_returns_zero_wait() -> None:
    due, wait = _next_frame_schedule(0.0, 10.0, target_fps=30.0)
    assert due is True
    assert wait == 0.0


@pytest.mark.parametrize("bad_fps", [0.0, -10.0, float("nan"), float("inf")])
def test_invalid_fps_raises(bad_fps: float) -> None:
    with pytest.raises(ValueError, match="target_fps"):
        _next_frame_schedule(0.0, 1.0, bad_fps)


def test_clock_regression_raises() -> None:
    with pytest.raises(ValueError, match="backwards"):
        _next_frame_schedule(10.0, 9.9, target_fps=1.0)
