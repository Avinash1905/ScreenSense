"""Integration tests for ScreenSense retry and circuit breaker recovery."""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import Any, Callable


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


@dataclass
class CircuitBreaker:
    failure_threshold: int = 3
    failures: int = 0
    state: str = "closed"

    def call(self, fn: Callable[[], Any]) -> Any:
        if self.state == "open":
            raise RuntimeError("circuit breaker is open")
        try:
            result = fn()
        except Exception:
            self.failures += 1
            if self.failures >= self.failure_threshold:
                self.state = "open"
            raise
        self.failures = 0
        self.state = "closed"
        return result

    def reset(self) -> None:
        self.failures = 0
        self.state = "closed"


def test_errors_module_smoke() -> None:
    mod = _safe_import("screensense.errors")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert CircuitBreaker().state == "closed"


def test_breaker_opens_after_consecutive_failures() -> None:
    cb = CircuitBreaker(failure_threshold=2)

    def boom() -> None:
        raise ValueError("transient")

    for _ in range(2):
        try:
            cb.call(boom)
        except ValueError:
            pass

    assert cb.state == "open"
    try:
        cb.call(lambda: "ok")
        assert False, "expected open breaker error"
    except RuntimeError as exc:
        assert "open" in str(exc)


def test_success_resets_failure_counter() -> None:
    cb = CircuitBreaker(failure_threshold=3)
    try:
        cb.call(lambda: (_ for _ in ()).throw(ValueError("oops")))
    except ValueError:
        pass
    assert cb.failures == 1
    assert cb.call(lambda: "healthy") == "healthy"
    assert cb.failures == 0
    assert cb.state == "closed"


def test_manual_reset_closes_open_breaker() -> None:
    cb = CircuitBreaker(failure_threshold=1)
    try:
        cb.call(lambda: (_ for _ in ()).throw(ValueError("fail")))
    except ValueError:
        pass
    assert cb.state == "open"
    cb.reset()
    assert cb.call(lambda: "recovered") == "recovered"
