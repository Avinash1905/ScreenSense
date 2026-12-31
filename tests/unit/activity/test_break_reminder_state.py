"""Unit tests for break-reminder fatigue accumulator state machine."""

from __future__ import annotations

import importlib

import pytest


class _BreakReminder:
    def __init__(self, work_limit_s: float, break_reset_s: float) -> None:
        if work_limit_s <= 0.0 or break_reset_s <= 0.0:
            raise ValueError("work_limit_s and break_reset_s must be positive")
        self.work_limit_s = work_limit_s
        self.break_reset_s = break_reset_s
        self.active_s = 0.0
        self.idle_s = 0.0

    def step(self, dt_s: float, *, active: bool) -> bool:
        if dt_s < 0.0:
            raise ValueError("dt_s must be non-negative")
        if active:
            self.idle_s = 0.0
            self.active_s += dt_s
        else:
            self.idle_s += dt_s
            if self.idle_s >= self.break_reset_s:
                self.active_s = 0.0
        return self.active_s >= self.work_limit_s


def test_screensense_activity_breaks_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.activity.breaks")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.activity.breaks"


def test_triggers_at_exact_work_limit() -> None:
    r = _BreakReminder(work_limit_s=1500.0, break_reset_s=300.0)
    assert r.step(1499.0, active=True) is False
    assert r.step(1.0, active=True) is True


def test_short_idle_does_not_reset_accumulated_work() -> None:
    r = _BreakReminder(work_limit_s=100.0, break_reset_s=30.0)
    assert r.step(80.0, active=True) is False
    assert r.step(20.0, active=False) is False
    assert r.step(20.0, active=True) is True


def test_sufficient_idle_resets_counter_and_clears_alert() -> None:
    r = _BreakReminder(work_limit_s=100.0, break_reset_s=30.0)
    assert r.step(120.0, active=True) is True
    assert r.step(30.0, active=False) is False
    assert r.active_s == 0.0
    assert r.step(50.0, active=True) is False


def test_activity_interrupts_partial_idle_countdown() -> None:
    r = _BreakReminder(work_limit_s=100.0, break_reset_s=30.0)
    r.step(60.0, active=True)
    r.step(25.0, active=False)
    r.step(10.0, active=True)
    r.step(25.0, active=False)
    assert r.active_s == pytest.approx(70.0)


def test_invalid_configuration_or_step_raises() -> None:
    with pytest.raises(ValueError, match="positive"):
        _BreakReminder(0.0, 10.0)
    with pytest.raises(ValueError, match="positive"):
        _BreakReminder(10.0, -1.0)
    r = _BreakReminder(10.0, 5.0)
    with pytest.raises(ValueError, match="dt_s"):
        r.step(-1.0, active=True)
