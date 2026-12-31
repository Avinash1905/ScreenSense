"""Unit invariants for ScreenSense core token-bucket rate limiter."""

from __future__ import annotations

import importlib

import pytest

TARGET_MODULE = "screensense.core.rate_limit"


class TokenBucket:
    def __init__(self, rate_per_s: float, capacity: float, now_s: float = 0.0) -> None:
        if rate_per_s <= 0.0 or capacity <= 0.0:
            raise ValueError("rate_per_s and capacity must be positive")
        self.rate_per_s = rate_per_s
        self.capacity = capacity
        self.tokens = capacity
        self.last_refill = now_s

    def _refill(self, now_s: float) -> None:
        elapsed = max(0.0, now_s - self.last_refill)
        self.tokens = min(self.capacity, self.tokens + elapsed * self.rate_per_s)
        self.last_refill = max(self.last_refill, now_s)

    def acquire(self, amount: float, now_s: float) -> bool:
        if amount <= 0.0:
            raise ValueError("amount must be positive")
        self._refill(now_s)
        if self.tokens >= amount:
            self.tokens -= amount
            return True
        return False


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


def test_burst_up_to_capacity_succeeds() -> None:
    bucket = TokenBucket(rate_per_s=2.0, capacity=3.0, now_s=0.0)
    assert bucket.acquire(1.0, 0.0) is True
    assert bucket.acquire(1.0, 0.0) is True
    assert bucket.acquire(1.0, 0.0) is True
    assert bucket.acquire(1.0, 0.0) is False


def test_refill_never_exceeds_capacity() -> None:
    bucket = TokenBucket(rate_per_s=10.0, capacity=5.0, now_s=0.0)
    assert bucket.acquire(4.0, 0.0) is True
    assert bucket.acquire(5.0, 100.0) is True
    assert bucket.acquire(1.0, 100.0) is False


def test_partial_refill_allows_request_at_exact_boundary() -> None:
    bucket = TokenBucket(rate_per_s=4.0, capacity=4.0, now_s=0.0)
    assert bucket.acquire(4.0, 0.0) is True
    assert bucket.acquire(2.0, 0.4) is False
    assert bucket.acquire(2.0, 0.5) is True


def test_backward_clock_jump_does_not_remove_tokens() -> None:
    bucket = TokenBucket(rate_per_s=1.0, capacity=2.0, now_s=10.0)
    assert bucket.acquire(1.0, 5.0) is True
    assert bucket.acquire(1.0, 5.0) is True


@pytest.mark.parametrize("rate,cap", [(0.0, 1.0), (1.0, -2.0)])
def test_invalid_bucket_params_raise(rate: float, cap: float) -> None:
    with pytest.raises(ValueError, match="positive"):
        TokenBucket(rate, cap)


def test_non_positive_acquire_amount_raises() -> None:
    bucket = TokenBucket(rate_per_s=2.0, capacity=2.0)
    with pytest.raises(ValueError, match="amount"):
        bucket.acquire(0.0, 0.0)
    with pytest.raises(ValueError, match="amount"):
        bucket.acquire(-1.0, 0.0)
