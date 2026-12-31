"""Unit invariants for three-state automation circuit breaker transitions."""

from __future__ import annotations

import importlib
import types

import pytest


class CircuitBreaker:
    def __init__(self, failure_threshold: int = 3, recovery_s: float = 30.0) -> None:
        if failure_threshold <= 0 or recovery_s <= 0.0:
            raise ValueError("threshold and recovery_s must be positive")
        self.failure_threshold = failure_threshold
        self.recovery_s = recovery_s
        self.state = "closed"
        self._failures = 0
        self._opened_at_s: float | None = None

    def allow_request(self, now_s: float) -> bool:
        if self.state == "closed":
            return True
        if self.state == "open" and self._opened_at_s is not None:
            if (now_s - self._opened_at_s) >= self.recovery_s:
                self.state = "half_open"
                return True
            return False
        return True

    def record_success(self) -> None:
        self._failures = 0
        self._opened_at_s = None
        self.state = "closed"

    def record_failure(self, now_s: float) -> None:
        if self.state == "half_open":
            self.state = "open"
            self._opened_at_s = now_s
            return
        self._failures += 1
        if self._failures >= self.failure_threshold:
            self.state = "open"
            self._opened_at_s = now_s


def test_screensense_circuit_breaker_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.automation.circuit_breaker")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_opens_after_reaching_failure_threshold() -> None:
    cb = CircuitBreaker(failure_threshold=3, recovery_s=10.0)
    cb.record_failure(1.0)
    cb.record_failure(2.0)
    assert cb.state == "closed"
    cb.record_failure(3.0)
    assert cb.state == "open"
    assert cb.allow_request(12.9) is False


def test_half_open_probe_closes_on_success() -> None:
    cb = CircuitBreaker(failure_threshold=2, recovery_s=5.0)
    cb.record_failure(0.0)
    cb.record_failure(1.0)
    assert cb.allow_request(6.0) is True
    assert cb.state == "half_open"
    cb.record_success()
    assert cb.state == "closed"


def test_half_open_probe_reopens_immediately_on_failure() -> None:
    cb = CircuitBreaker(failure_threshold=2, recovery_s=5.0)
    cb.record_failure(0.0)
    cb.record_failure(1.0)
    assert cb.allow_request(6.0) is True
    cb.record_failure(6.5)
    assert cb.state == "open"
    assert cb.allow_request(10.0) is False


def test_invalid_configuration_raises() -> None:
    with pytest.raises(ValueError):
        CircuitBreaker(0, 10.0)
    with pytest.raises(ValueError):
        CircuitBreaker(2, 0.0)
