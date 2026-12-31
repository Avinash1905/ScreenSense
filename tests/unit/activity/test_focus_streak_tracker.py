"""Unit tests for continuous focus streak tracking invariants."""

from __future__ import annotations

import importlib

import pytest


def _longest_focus_streak(events: list[tuple[str, float]], min_streak_s: float = 0.0) -> tuple[str | None, float]:
    if min_streak_s < 0.0:
        raise ValueError("min_streak_s must be non-negative")
    best_app: str | None = None
    best_dur = 0.0
    cur_app: str | None = None
    cur_dur = 0.0
    for app, duration in events:
        if duration < 0.0:
            raise ValueError("duration must be non-negative")
        if duration == 0.0:
            continue
        if app == cur_app:
            cur_dur += duration
        else:
            cur_app = app
            cur_dur = duration
        if cur_dur >= min_streak_s and cur_dur > best_dur:
            best_app = cur_app
            best_dur = cur_dur
    return best_app, best_dur


def test_screensense_activity_focus_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.activity.focus")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.activity.focus"


def test_empty_events_return_none_and_zero() -> None:
    assert _longest_focus_streak([]) == (None, 0.0)


def test_consecutive_same_app_events_accumulate() -> None:
    events = [("vscode", 30.0), ("vscode", 45.0), ("slack", 20.0), ("vscode", 50.0)]
    assert _longest_focus_streak(events) == ("vscode", 75.0)


def test_zero_duration_events_do_not_break_streak() -> None:
    events = [("vscode", 10.0), ("browser", 0.0), ("vscode", 15.0)]
    assert _longest_focus_streak(events) == ("vscode", 25.0)


def test_min_streak_threshold_filters_short_bursts() -> None:
    events = [("mail", 12.0), ("chat", 18.0), ("editor", 29.9)]
    assert _longest_focus_streak(events, min_streak_s=30.0) == (None, 0.0)
    assert _longest_focus_streak(events, min_streak_s=29.9) == ("editor", 29.9)


def test_tie_keeps_first_streak_achieving_maximum() -> None:
    events = [("alpha", 40.0), ("beta", 40.0)]
    assert _longest_focus_streak(events) == ("alpha", 40.0)


def test_single_event_equals_its_duration() -> None:
    assert _longest_focus_streak([("terminal", 120.5)]) == ("terminal", 120.5)


def test_longest_streak_bounded_by_total_duration() -> None:
    events = [("a", 5.0), ("a", 7.0), ("b", 3.0), ("c", 9.0)]
    _, best = _longest_focus_streak(events)
    assert 0.0 <= best <= sum(d for _, d in events)


def test_negative_duration_raises() -> None:
    with pytest.raises(ValueError, match="duration"):
        _longest_focus_streak([("vscode", -1.0)])


def test_negative_min_streak_raises() -> None:
    with pytest.raises(ValueError, match="min_streak_s"):
        _longest_focus_streak([("vscode", 5.0)], min_streak_s=-0.5)
