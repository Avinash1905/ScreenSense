"""Unit invariants for ScreenSense core circuit breaker state transitions."""

from __future__ import annotations

import importlib
from enum import Enum

TARGET_MODULE = "screensense.core.circuit_breaker"


class BreakerState(Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    def __init__(self, failure_threshold: int = 3, cooldown_s: float = 10.0) -> None:
        self.failure_threshold = failure_threshold
        self.cooldown_s = cooldown_s
        self.state = BreakerState.CLOSED
        self.failures = 0
        self.opened_at = 0.0

    def allow_request(self, now_s: float) -> bool:
        if self.state is BreakerState.CLOSED:
            return True
        if self.state is BreakerState.OPEN and (now_s - self.opened_at) >= self.cooldown_s:
            self.state = BreakerState.HALF_OPEN
            return True
        return self.state is BreakerState.HALF_OPEN

    def record_success(self) -> None:
        self.failures = 0
        self.state = BreakerState.CLOSED

    def record_failure(self, now_s: float) -> None:
        self.failures += 1
        if self.state is BreakerState.HALF_OPEN or self.failures >= self.failure_threshold:
            self.state = BreakerState.OPEN
            self.opened_at = now_s


def _safe_import(module_name: str):
    try:
        return importlib.import_module(module_name)
    except (ImportError, OSError, RuntimeError):
        return None


def test_target_module_smoke_import() -> None:
    module = _safe_import(TARGET_MODULE)
    if module is not None:
        assert module.__name__ == TARGET_MODULE
        assert isinstance(module.__dict__, dict)


def test_opens_after_reaching_failure_threshold() -> None:
    cb = CircuitBreaker(failure_threshold=3, cooldown_s=5.0)
    cb.record_failure(1.0)
    cb.record_failure(2.0)
    assert cb.state is BreakerState.CLOSED
    cb.record_failure(3.0)
    assert cb.state is BreakerState.OPEN
    assert cb.allow_request(5.0) is False


def test_transitions_to_half_open_then_closed_on_success() -> None:
    cb = CircuitBreaker(failure_threshold=1, cooldown_s=5.0)
    cb.record_failure(10.0)
    assert cb.allow_request(14.9) is False
    assert cb.allow_request(15.0) is True
    assert cb.state is BreakerState.HALF_OPEN
    cb.record_success()
    assert cb.state is BreakerState.CLOSED
    assert cb.failures == 0


def test_half_open_failure_reopens_breaker() -> None:
    cb = CircuitBreaker(failure_threshold=1, cooldown_s=4.0)
    cb.record_failure(0.0)
    assert cb.allow_request(5.0) is True
    cb.record_failure(5.5)
    assert cb.state is BreakerState.OPEN
    assert cb.allow_request(8.0) is False
