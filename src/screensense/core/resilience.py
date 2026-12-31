"""Retry policies, exponential backoff, circuit breaker, and rate limiter."""

from __future__ import annotations

import random
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import TypeVar

from screensense.core.exceptions import CircuitOpenError, RetryExhaustedError

T = TypeVar("T")


class CircuitState(str, Enum):
    """Operational states of a circuit breaker."""

    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    """Configuration controlling retry attempts and backoff timing."""

    max_attempts: int = 3
    base_delay_s: float = 0.05
    max_delay_s: float = 2.0
    backoff_multiplier: float = 2.0
    jitter_ratio: float = 0.1
    retry_on: tuple[type[BaseException], ...] = (Exception,)

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if self.base_delay_s < 0.0 or self.max_delay_s < 0.0:
            raise ValueError("delays must be non-negative")
        if self.backoff_multiplier < 1.0:
            raise ValueError("backoff_multiplier must be >= 1.0")
        if not (0.0 <= self.jitter_ratio <= 1.0):
            raise ValueError("jitter_ratio must be in [0.0, 1.0]")


def compute_backoff_delay(
    attempt: int,
    policy: RetryPolicy,
    *,
    rng: random.Random | None = None,
) -> float:
    """Compute exponential backoff delay in seconds for a 1-indexed retry attempt."""
    exponent = max(0, attempt - 1)
    raw_delay = min(policy.max_delay_s, policy.base_delay_s * (policy.backoff_multiplier**exponent))
    if policy.jitter_ratio == 0.0 or raw_delay == 0.0:
        return raw_delay
    generator = rng if rng is not None else random
    spread = raw_delay * policy.jitter_ratio
    return max(0.0, raw_delay + generator.uniform(-spread, spread))


def retry_call(
    func: Callable[[], T],
    policy: RetryPolicy | None = None,
    *,
    sleep_fn: Callable[[float], None] = time.sleep,
    should_retry: Callable[[BaseException], bool] | None = None,
    on_retry: Callable[[int, BaseException, float], None] | None = None,
) -> T:
    """Execute a zero-argument callable with retries and backoff."""
    cfg = policy or RetryPolicy()
    last_error: BaseException | None = None
    for attempt in range(1, cfg.max_attempts + 1):
        try:
            return func()
        except cfg.retry_on as exc:
            last_error = exc
            allowed = True if should_retry is None else should_retry(exc)
            if not allowed or attempt == cfg.max_attempts:
                break
            delay = compute_backoff_delay(attempt, cfg)
            if on_retry is not None:
                on_retry(attempt, exc, delay)
            if delay > 0.0:
                sleep_fn(delay)
    raise RetryExhaustedError(
        f"Operation failed after {attempt} attempt(s)",
        context={"attempts": attempt, "last_error": str(last_error)},
    ) from last_error


@dataclass(frozen=True, slots=True)
class CircuitBreakerConfig:
    """Thresholds controlling circuit breaker transitions."""

    failure_threshold: int = 5
    recovery_timeout_s: float = 30.0
    half_open_max_calls: int = 1

    def __post_init__(self) -> None:
        if self.failure_threshold < 1:
            raise ValueError("failure_threshold must be >= 1")
        if self.recovery_timeout_s <= 0.0:
            raise ValueError("recovery_timeout_s must be positive")
        if self.half_open_max_calls < 1:
            raise ValueError("half_open_max_calls must be >= 1")


class CircuitBreaker:
    """Thread-safe circuit breaker guarding flaky external or OS operations."""

    def __init__(
        self,
        name: str,
        config: CircuitBreakerConfig | None = None,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.name = name
        self.config = config or CircuitBreakerConfig()
        self._clock = clock
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._opened_at = 0.0
        self._half_open_in_flight = 0
        self._lock = threading.Lock()

    @property
    def state(self) -> CircuitState:
        """Current circuit breaker state, promoting OPEN to HALF_OPEN after recovery timeout."""
        with self._lock:
            self._maybe_transition_to_half_open()
            return self._state

    @property
    def failure_count(self) -> int:
        """Number of consecutive failures recorded in the current window."""
        with self._lock:
            return self._failure_count

    def _maybe_transition_to_half_open(self) -> None:
        if self._state is CircuitState.OPEN:
            elapsed = self._clock() - self._opened_at
            if elapsed >= self.config.recovery_timeout_s:
                self._state = CircuitState.HALF_OPEN
                self._half_open_in_flight = 0

    def _acquire(self) -> bool:
        with self._lock:
            self._maybe_transition_to_half_open()
            if self._state is CircuitState.OPEN:
                raise CircuitOpenError(
                    f"Circuit breaker {self.name!r} is open",
                    context={"breaker": self.name, "failure_count": self._failure_count},
                )
            if self._state is CircuitState.HALF_OPEN:
                if self._half_open_in_flight >= self.config.half_open_max_calls:
                    raise CircuitOpenError(
                        f"Circuit breaker {self.name!r} half-open probe limit reached",
                        context={"breaker": self.name},
                    )
                self._half_open_in_flight += 1
                return True
            return False

    def _record_success(self, was_probe: bool) -> None:
        with self._lock:
            self._failure_count = 0
            if was_probe or self._state is CircuitState.HALF_OPEN:
                self._half_open_in_flight = max(0, self._half_open_in_flight - 1)
                self._state = CircuitState.CLOSED

    def _record_failure(self, was_probe: bool) -> None:
        with self._lock:
            if was_probe:
                self._half_open_in_flight = max(0, self._half_open_in_flight - 1)
            self._failure_count += 1
            if self._state is CircuitState.HALF_OPEN or self._failure_count >= self.config.failure_threshold:
                self._state = CircuitState.OPEN
                self._opened_at = self._clock()

    def call(self, func: Callable[[], T]) -> T:
        """Execute a callable guarded by this circuit breaker."""
        was_probe = self._acquire()
        try:
            result = func()
        except BaseException:
            self._record_failure(was_probe)
            raise
        self._record_success(was_probe)
        return result

    def reset(self) -> None:
        """Manually reset the breaker to the CLOSED state."""
        with self._lock:
            self._state = CircuitState.CLOSED
            self._failure_count = 0
            self._half_open_in_flight = 0
            self._opened_at = 0.0


class TokenBucketRateLimiter:
    """Thread-safe token-bucket rate limiter."""

    def __init__(
        self,
        rate_per_second: float,
        capacity: float | None = None,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if rate_per_second <= 0.0:
            raise ValueError("rate_per_second must be positive")
        self.rate_per_second = rate_per_second
        self.capacity = rate_per_second if capacity is None else capacity
        if self.capacity <= 0.0:
            raise ValueError("capacity must be positive")
        self._clock = clock
        self._tokens = self.capacity
        self._last_refill = clock()
        self._lock = threading.Lock()

    def allow(self, tokens: float = 1.0) -> bool:
        """Consume tokens if available and return True, otherwise False."""
        if tokens < 0.0:
            raise ValueError("tokens must be non-negative")
        with self._lock:
            now = self._clock()
            elapsed = max(0.0, now - self._last_refill)
            self._last_refill = now
            self._tokens = min(self.capacity, self._tokens + elapsed * self.rate_per_second)
            if self._tokens >= tokens:
                self._tokens -= tokens
                return True
            return False
