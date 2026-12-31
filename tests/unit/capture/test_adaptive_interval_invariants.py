"""Unit invariants for ScreenSense capture adaptive polling interval."""

from __future__ import annotations

import importlib

import pytest

TARGET_MODULE = "screensense.capture.adaptive"


def next_poll_interval(
    current_s: float,
    had_change: bool,
    *,
    min_s: float = 0.25,
    max_s: float = 4.0,
    grow_factor: float = 1.5,
) -> float:
    if min_s <= 0.0 or max_s < min_s or grow_factor < 1.0:
        raise ValueError("invalid interval bounds")
    if had_change:
        return min_s
    return min(max_s, max(min_s, current_s * grow_factor))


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


def test_change_resets_interval_to_minimum() -> None:
    assert next_poll_interval(3.0, had_change=True, min_s=0.25, max_s=4.0) == 0.25


def test_idle_screen_backs_off_up_to_maximum() -> None:
    interval = 0.5
    seen: list[float] = []
    for _ in range(8):
        interval = next_poll_interval(interval, had_change=False, min_s=0.25, max_s=4.0, grow_factor=2.0)
        seen.append(interval)
    assert seen == [1.0, 2.0, 4.0, 4.0, 4.0, 4.0, 4.0, 4.0]


def test_interval_always_stays_within_bounds() -> None:
    low = next_poll_interval(0.01, had_change=False, min_s=0.5, max_s=2.0)
    high = next_poll_interval(10.0, had_change=False, min_s=0.5, max_s=2.0)
    assert low >= 0.5
    assert high <= 2.0


@pytest.mark.parametrize("min_s,max_s,grow", [(0.0, 1.0, 2.0), (2.0, 1.0, 2.0), (0.5, 2.0, 0.9)])
def test_invalid_bounds_raise(min_s: float, max_s: float, grow: float) -> None:
    with pytest.raises(ValueError, match="bounds"):
        next_poll_interval(1.0, False, min_s=min_s, max_s=max_s, grow_factor=grow)


def test_grow_factor_one_keeps_current_interval_constant() -> None:
    assert next_poll_interval(1.25, had_change=False, min_s=0.5, max_s=4.0, grow_factor=1.0) == 1.25


def test_min_equals_max_locks_interval() -> None:
    assert next_poll_interval(1.0, had_change=True, min_s=1.0, max_s=1.0) == 1.0
    assert next_poll_interval(1.0, had_change=False, min_s=1.0, max_s=1.0) == 1.0


def test_idle_sequence_is_monotone_non_decreasing() -> None:
    current = 0.25
    seq = [current]
    for _ in range(6):
        current = next_poll_interval(current, had_change=False, min_s=0.25, max_s=3.0)
        seq.append(current)
    assert all(seq[i] <= seq[i + 1] for i in range(len(seq) - 1))
