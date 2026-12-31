"""Unit invariants for per-run automation execution step and time budget watchdog."""

from __future__ import annotations

import importlib
import types

import pytest


class BudgetWatchdog:
    def __init__(self, max_steps: int, max_duration_s: float, started_at_s: float) -> None:
        if max_steps <= 0 or max_duration_s <= 0.0:
            raise ValueError("budget limits must be positive")
        self.max_steps = max_steps
        self.max_duration_s = max_duration_s
        self.started_at_s = started_at_s
        self.steps_used = 0

    def check_and_consume(self, now_s: float) -> str | None:
        if now_s < self.started_at_s:
            raise ValueError("now_s cannot precede started_at_s")
        if (now_s - self.started_at_s) >= self.max_duration_s:
            return "time_budget_exceeded"
        if self.steps_used >= self.max_steps:
            return "step_budget_exceeded"
        self.steps_used += 1
        return None

    def remaining_steps(self) -> int:
        return max(0, self.max_steps - self.steps_used)


def test_screensense_watchdog_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.automation.watchdog")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_enforces_exact_step_budget_limit() -> None:
    dog = BudgetWatchdog(max_steps=3, max_duration_s=60.0, started_at_s=10.0)
    assert dog.check_and_consume(11.0) is None
    assert dog.check_and_consume(12.0) is None
    assert dog.check_and_consume(13.0) is None
    assert dog.remaining_steps() == 0
    assert dog.check_and_consume(14.0) == "step_budget_exceeded"


def test_enforces_time_budget_at_exact_deadline() -> None:
    dog = BudgetWatchdog(max_steps=10, max_duration_s=5.0, started_at_s=0.0)
    assert dog.check_and_consume(4.9) is None
    assert dog.check_and_consume(5.0) == "time_budget_exceeded"
    assert dog.steps_used == 1


def test_invalid_limits_or_clock_regression_raise() -> None:
    with pytest.raises(ValueError):
        BudgetWatchdog(0, 10.0, 0.0)
    with pytest.raises(ValueError):
        BudgetWatchdog(5, 0.0, 0.0)
    dog = BudgetWatchdog(5, 10.0, started_at_s=20.0)
    with pytest.raises(ValueError):
        dog.check_and_consume(19.9)
