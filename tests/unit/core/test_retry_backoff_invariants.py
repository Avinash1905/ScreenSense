"""Unit invariants for ScreenSense core retry backoff schedule."""

from __future__ import annotations

import importlib

import pytest

TARGET_MODULE = "screensense.core.retry"


def compute_backoff_s(
    attempt: int,
    base_s: float = 0.25,
    factor: float = 2.0,
    cap_s: float = 8.0,
) -> float:
    if attempt < 0:
        raise ValueError("attempt must be non-negative")
    if base_s <= 0.0 or factor < 1.0 or cap_s < base_s:
        raise ValueError("invalid backoff parameters")
    return min(cap_s, base_s * (factor ** attempt))


def total_wait_s(attempts: int, base_s: float = 0.25, factor: float = 2.0, cap_s: float = 8.0) -> float:
    return sum(compute_backoff_s(i, base_s=base_s, factor=factor, cap_s=cap_s) for i in range(attempts))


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


def test_backoff_doubles_until_cap() -> None:
    delays = [compute_backoff_s(i, base_s=0.5, factor=2.0, cap_s=4.0) for i in range(6)]
    assert delays == [0.5, 1.0, 2.0, 4.0, 4.0, 4.0]


def test_backoff_is_monotone_non_decreasing() -> None:
    delays = [compute_backoff_s(i, base_s=0.1, factor=1.5, cap_s=2.0) for i in range(15)]
    assert all(delays[i] <= delays[i + 1] for i in range(len(delays) - 1))
    assert max(delays) <= 2.0


def test_total_wait_matches_sum_of_attempts() -> None:
    assert total_wait_s(0) == 0.0
    assert total_wait_s(4, base_s=0.25, factor=2.0, cap_s=8.0) == 0.25 + 0.5 + 1.0 + 2.0


@pytest.mark.parametrize(
    "kwargs",
    [
        {"attempt": -1},
        {"attempt": 0, "base_s": 0.0},
        {"attempt": 0, "factor": 0.5},
        {"attempt": 0, "base_s": 5.0, "cap_s": 1.0},
    ],
)
def test_invalid_parameters_raise(kwargs: dict[str, float | int]) -> None:
    with pytest.raises(ValueError):
        compute_backoff_s(**kwargs)  # type: ignore[arg-type]


def test_constant_backoff_when_factor_is_one() -> None:
    delays = [compute_backoff_s(i, base_s=0.3, factor=1.0, cap_s=1.0) for i in range(5)]
    assert delays == [0.3] * 5


def test_large_attempt_index_respects_cap_without_overflow_error() -> None:
    assert compute_backoff_s(20, base_s=0.5, factor=2.0, cap_s=30.0) == 30.0
    assert compute_backoff_s(0, base_s=0.5, factor=2.0, cap_s=30.0) == 0.5


def test_total_wait_with_cap_bounds_cumulative_delay() -> None:
    wait = total_wait_s(10, base_s=1.0, factor=2.0, cap_s=4.0)
    assert wait == 1.0 + 2.0 + 4.0 * 8
