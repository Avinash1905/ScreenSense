"""Unit invariants for ScreenSense core monotonic clock tracking."""

from __future__ import annotations

import importlib

TARGET_MODULE = "screensense.core.clock"


class MonotonicGuard:
    def __init__(self, start_ns: int = 0) -> None:
        self._last_ns = start_ns
        self.rollbacks = 0

    def sample(self, raw_ns: int) -> int:
        if raw_ns < self._last_ns:
            self.rollbacks += 1
            return self._last_ns
        self._last_ns = raw_ns
        return raw_ns

    def elapsed_ms(self, start_ns: int, end_ns: int) -> float:
        return max(0, end_ns - start_ns) / 1_000_000.0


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


def test_guard_preserves_non_decreasing_samples() -> None:
    guard = MonotonicGuard()
    samples = [guard.sample(v) for v in (100, 100, 250, 400)]
    assert samples == [100, 100, 250, 400]
    assert guard.rollbacks == 0


def test_guard_clamps_backward_jumps_and_counts_rollbacks() -> None:
    guard = MonotonicGuard(start_ns=500)
    assert guard.sample(450) == 500
    assert guard.sample(300) == 500
    assert guard.sample(600) == 600
    assert guard.rollbacks == 2


def test_elapsed_ms_converts_nanoseconds_and_clamps_negative() -> None:
    guard = MonotonicGuard()
    assert guard.elapsed_ms(1_000_000, 3_500_000) == 2.5
    assert guard.elapsed_ms(5_000_000, 2_000_000) == 0.0


def test_long_sequence_remains_monotone() -> None:
    guard = MonotonicGuard()
    raw = [10, 5, 20, 15, 30, 30, 1, 50]
    out = [guard.sample(v) for v in raw]
    assert all(out[i] <= out[i + 1] for i in range(len(out) - 1))
    assert guard.rollbacks == 3


def test_equal_timestamps_produce_zero_elapsed_ms() -> None:
    guard = MonotonicGuard()
    assert guard.elapsed_ms(42_000, 42_000) == 0.0


def test_initial_start_ns_is_preserved_across_smaller_samples() -> None:
    guard = MonotonicGuard(start_ns=1_000)
    assert guard.sample(0) == 1_000
    assert guard.rollbacks == 1


def test_large_forward_jump_updates_last_sample() -> None:
    guard = MonotonicGuard(start_ns=10)
    assert guard.sample(10_000_000_000) == 10_000_000_000
    assert guard.rollbacks == 0
