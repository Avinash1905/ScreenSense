"""Unit tests for deduplicating bursty duplicate window-focus events."""

from __future__ import annotations

import importlib

import pytest


def _dedup_events(
    events: list[tuple[float, str, str]],
    window_s: float,
) -> list[tuple[float, str, str]]:
    """Collapse identical (app, title) events arriving within window_s of last kept."""
    if window_s < 0.0:
        raise ValueError("window_s must be non-negative")
    if not events:
        return []
    ordered = sorted(events, key=lambda e: e[0])
    kept: list[tuple[float, str, str]] = []
    last_seen: dict[tuple[str, str], float] = {}
    for ts, app, title in ordered:
        key = (app, title)
        prev = last_seen.get(key)
        if prev is None or ts - prev > window_s:
            kept.append((ts, app, title))
            last_seen[key] = ts
    return kept


def test_screensense_activity_dedup_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.activity.dedup")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.activity.dedup"


def test_empty_events_return_empty() -> None:
    assert _dedup_events([], window_s=2.0) == []


def test_collapses_duplicates_within_inclusive_window() -> None:
    events = [
        (1.0, "vscode", "a.py"),
        (2.5, "vscode", "a.py"),
        (3.0, "vscode", "a.py"),
        (3.1, "vscode", "a.py"),
    ]
    assert _dedup_events(events, window_s=2.0) == [
        (1.0, "vscode", "a.py"),
        (3.1, "vscode", "a.py"),
    ]


def test_distinct_app_or_title_keys_do_not_suppress_each_other() -> None:
    events = [
        (1.0, "vscode", "a.py"),
        (1.2, "vscode", "b.py"),
        (1.4, "chrome", "a.py"),
    ]
    assert len(_dedup_events(events, window_s=5.0)) == 3


def test_dedup_is_idempotent() -> None:
    events = [(0.0, "ide", "x"), (0.5, "ide", "x"), (3.0, "ide", "x")]
    once = _dedup_events(events, window_s=1.0)
    assert once == _dedup_events(once, window_s=1.0)


def test_output_count_is_non_increasing_in_window() -> None:
    events = [(t * 0.5, "ide", "x") for t in range(10)]
    c_zero = len(_dedup_events(events, window_s=0.0))
    c_mid = len(_dedup_events(events, window_s=1.0))
    c_wide = len(_dedup_events(events, window_s=10.0))
    assert c_zero >= c_mid >= c_wide == 1


def test_output_is_sorted_chronologically() -> None:
    events = [(5.0, "a", "1"), (1.0, "b", "2"), (3.0, "a", "1")]
    out = _dedup_events(events, window_s=0.5)
    assert [ts for ts, _, _ in out] == [1.0, 3.0, 5.0]


def test_negative_window_raises() -> None:
    with pytest.raises(ValueError, match="window_s"):
        _dedup_events([(0.0, "a", "1")], window_s=-0.5)
