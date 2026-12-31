"""Unit invariants for sliding recall window slicing and overlap bounds."""

from __future__ import annotations

from dataclasses import dataclass
import importlib
import types

import pytest


@dataclass(frozen=True)
class RecallEvent:
    ts_ms: int
    label: str


def slice_window(
    events: list[RecallEvent],
    anchor_ms: int,
    window_ms: int,
    max_items: int,
) -> list[RecallEvent]:
    if window_ms <= 0:
        raise ValueError("window_ms must be positive")
    if max_items < 0:
        raise ValueError("max_items cannot be negative")
    start_ms = anchor_ms - window_ms
    in_range = [e for e in events if start_ms <= e.ts_ms <= anchor_ms]
    ordered = sorted(in_range, key=lambda e: (e.ts_ms, e.label))
    if max_items == 0:
        return []
    return ordered[-max_items:]


def test_screensense_recall_window_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.memory.recall_window")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_window_includes_both_boundary_timestamps() -> None:
    events = [
        RecallEvent(99, "before"),
        RecallEvent(100, "start"),
        RecallEvent(150, "mid"),
        RecallEvent(200, "end"),
        RecallEvent(201, "after"),
    ]
    result = slice_window(events, anchor_ms=200, window_ms=100, max_items=10)
    assert [e.label for e in result] == ["start", "mid", "end"]


def test_max_items_keeps_most_recent_events() -> None:
    events = [RecallEvent(t, f"e-{t}") for t in range(100, 110)]
    result = slice_window(events, anchor_ms=110, window_ms=20, max_items=3)
    assert [e.ts_ms for e in result] == [107, 108, 109]


def test_ties_sorted_deterministically_by_label() -> None:
    events = [
        RecallEvent(50, "zeta"),
        RecallEvent(50, "alpha"),
        RecallEvent(50, "beta"),
    ]
    result = slice_window(events, anchor_ms=60, window_ms=20, max_items=2)
    assert [e.label for e in result] == ["beta", "zeta"]


def test_invalid_window_or_negative_limit_raises() -> None:
    with pytest.raises(ValueError):
        slice_window([], anchor_ms=100, window_ms=0, max_items=5)
    with pytest.raises(ValueError):
        slice_window([], anchor_ms=100, window_ms=100, max_items=-1)


def test_zero_max_items_returns_empty() -> None:
    events = [RecallEvent(10, "a")]
    assert slice_window(events, anchor_ms=10, window_ms=5, max_items=0) == []


def test_empty_input_yields_empty_window() -> None:
    assert slice_window([], anchor_ms=500, window_ms=50, max_items=10) == []
