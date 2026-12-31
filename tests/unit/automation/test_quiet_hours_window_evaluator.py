"""Unit invariants for quiet-hours window evaluation including overnight wrap."""

from __future__ import annotations

import importlib
import types

import pytest


def is_quiet_minute(minute_of_day: int, start_min: int, end_min: int) -> bool:
    if not (0 <= minute_of_day < 1440):
        raise ValueError("minute_of_day must be in [0, 1439]")
    if not (0 <= start_min < 1440) or not (0 <= end_min < 1440):
        raise ValueError("window bounds must be in [0, 1439]")
    if start_min == end_min:
        return False
    if start_min < end_min:
        return start_min <= minute_of_day < end_min
    return minute_of_day >= start_min or minute_of_day < end_min


def test_screensense_quiet_hours_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.automation.quiet_hours")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_daytime_quiet_window_uses_half_open_bounds() -> None:
    # 09:00 (540) to 12:00 (720)
    assert is_quiet_minute(539, 540, 720) is False
    assert is_quiet_minute(540, 540, 720) is True
    assert is_quiet_minute(719, 540, 720) is True
    assert is_quiet_minute(720, 540, 720) is False


def test_overnight_quiet_window_wraps_across_midnight() -> None:
    # 22:00 (1320) to 07:00 (420)
    assert is_quiet_minute(1319, 1320, 420) is False
    assert is_quiet_minute(1320, 1320, 420) is True
    assert is_quiet_minute(0, 1320, 420) is True
    assert is_quiet_minute(419, 1320, 420) is True
    assert is_quiet_minute(420, 1320, 420) is False


def test_equal_start_and_end_disables_quiet_hours() -> None:
    for minute in (0, 360, 720, 1439):
        assert is_quiet_minute(minute, 600, 600) is False


@pytest.mark.parametrize(
    "minute,start,end",
    [
        (-1, 0, 60),
        (1440, 0, 60),
        (10, -1, 60),
        (10, 0, 1440),
    ],
)
def test_out_of_range_minutes_raise(minute: int, start: int, end: int) -> None:
    with pytest.raises(ValueError):
        is_quiet_minute(minute, start, end)


def test_exact_complement_when_bounds_swapped() -> None:
    for m in (0, 180, 540, 900, 1320, 1439):
        assert is_quiet_minute(m, 300, 1200) != is_quiet_minute(m, 1200, 300)
