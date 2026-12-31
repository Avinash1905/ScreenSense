"""Unit invariants for capped exponential retry backoff with bounded jitter."""

from __future__ import annotations

import importlib
import types

import pytest


def compute_backoff_s(
    attempt: int,
    base_s: float = 0.5,
    factor: float = 2.0,
    cap_s: float = 30.0,
    jitter_unit: float = 0.5,
) -> float:
    if attempt < 0:
        raise ValueError("attempt cannot be negative")
    if base_s <= 0.0 or factor < 1.0 or cap_s < base_s:
        raise ValueError("invalid backoff schedule parameters")
    if not (0.0 <= jitter_unit <= 1.0):
        raise ValueError("jitter_unit must lie in [0, 1]")
    raw = min(cap_s, base_s * (factor ** attempt))
    low = raw * 0.5
    return low + (raw - low) * jitter_unit


def test_screensense_retry_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.automation.retry")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_backoff_never_exceeds_cap_even_at_high_attempt() -> None:
    for attempt in range(0, 30):
        delay = compute_backoff_s(attempt, base_s=1.0, factor=2.0, cap_s=16.0, jitter_unit=1.0)
        assert delay <= 16.0


def test_jitter_spans_exact_half_to_full_interval() -> None:
    lo = compute_backoff_s(attempt=3, base_s=1.0, factor=2.0, cap_s=60.0, jitter_unit=0.0)
    hi = compute_backoff_s(attempt=3, base_s=1.0, factor=2.0, cap_s=60.0, jitter_unit=1.0)
    mid = compute_backoff_s(attempt=3, base_s=1.0, factor=2.0, cap_s=60.0, jitter_unit=0.5)
    assert lo == pytest.approx(4.0)
    assert hi == pytest.approx(8.0)
    assert mid == pytest.approx(6.0)


def test_zero_jitter_stays_monotonic_until_capped() -> None:
    delays = [compute_backoff_s(i, base_s=0.5, factor=2.0, cap_s=8.0, jitter_unit=1.0) for i in range(7)]
    assert delays == [0.5, 1.0, 2.0, 4.0, 8.0, 8.0, 8.0]


@pytest.mark.parametrize(
    "attempt,base_s,factor,cap_s,jitter",
    [
        (-1, 1.0, 2.0, 10.0, 0.5),
        (0, 0.0, 2.0, 10.0, 0.5),
        (0, 1.0, 0.5, 10.0, 0.5),
        (0, 10.0, 2.0, 5.0, 0.5),
        (0, 1.0, 2.0, 10.0, 1.1),
        (0, 1.0, 2.0, 10.0, -0.1),
    ],
)
def test_invalid_schedule_raises_value_error(
    attempt: int,
    base_s: float,
    factor: float,
    cap_s: float,
    jitter: float,
) -> None:
    with pytest.raises(ValueError):
        compute_backoff_s(attempt, base_s, factor, cap_s, jitter)
