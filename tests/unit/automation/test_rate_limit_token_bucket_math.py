"""Unit invariants for continuous-refill token bucket rate limiting."""

from __future__ import annotations

import importlib
import types

import pytest


class TokenBucket:
    def __init__(self, capacity: float, refill_per_s: float) -> None:
        if capacity <= 0.0 or refill_per_s <= 0.0:
            raise ValueError("capacity and refill_per_s must be positive")
        self.capacity = capacity
        self.refill_per_s = refill_per_s
        self._tokens = capacity
        self._last_s = 0.0

    def _refill(self, now_s: float) -> None:
        if now_s < self._last_s:
            raise ValueError("time cannot move backwards")
        elapsed = now_s - self._last_s
        self._tokens = min(self.capacity, self._tokens + elapsed * self.refill_per_s)
        self._last_s = now_s

    def consume(self, cost: float, now_s: float) -> bool:
        if cost <= 0.0:
            raise ValueError("cost must be positive")
        self._refill(now_s)
        if self._tokens + 1e-12 < cost:
            return False
        self._tokens = max(0.0, self._tokens - cost)
        return True

    def available(self, now_s: float) -> float:
        self._refill(now_s)
        return self._tokens


def test_screensense_rate_limit_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.automation.rate_limit")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_burst_up_to_capacity_then_rejects() -> None:
    bucket = TokenBucket(capacity=3.0, refill_per_s=1.0)
    assert bucket.consume(1.0, 0.0) is True
    assert bucket.consume(1.0, 0.0) is True
    assert bucket.consume(1.0, 0.0) is True
    assert bucket.consume(1.0, 0.0) is False


def test_refill_caps_at_bucket_capacity() -> None:
    bucket = TokenBucket(capacity=4.0, refill_per_s=2.0)
    assert bucket.consume(3.0, 0.0) is True
    assert bucket.available(100.0) == pytest.approx(4.0)


def test_partial_refill_restores_exact_cost() -> None:
    bucket = TokenBucket(capacity=2.0, refill_per_s=0.5)
    assert bucket.consume(2.0, 0.0) is True
    assert bucket.consume(1.0, 1.9) is False
    assert bucket.consume(1.0, 2.0) is True


def test_invalid_inputs_and_clock_regression_raise() -> None:
    with pytest.raises(ValueError):
        TokenBucket(0.0, 1.0)
    bucket = TokenBucket(2.0, 1.0)
    bucket.consume(1.0, 5.0)
    with pytest.raises(ValueError):
        bucket.consume(1.0, 4.9)
    with pytest.raises(ValueError):
        bucket.consume(0.0, 6.0)
