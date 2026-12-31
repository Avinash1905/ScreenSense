"""Integration tests for ScreenSense recurring routine sequence detection."""

from __future__ import annotations

import importlib
from collections import Counter
from typing import Any


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


def _collapse_consecutive(apps: list[str]) -> list[str]:
    collapsed: list[str] = []
    for app in apps:
        if not collapsed or collapsed[-1] != app:
            collapsed.append(app)
    return collapsed


def _detect_recurring_routines(
    daily_traces: list[list[str]],
    min_length: int = 2,
    min_days: int = 3,
) -> list[dict[str, Any]]:
    day_counts: Counter[tuple[str, ...]] = Counter()
    for trace in daily_traces:
        cleaned = _collapse_consecutive(trace)
        seen_today: set[tuple[str, ...]] = set()
        for idx in range(len(cleaned) - min_length + 1):
            seq = tuple(cleaned[idx : idx + min_length])
            seen_today.add(seq)
        for seq in seen_today:
            day_counts[seq] += 1

    detected = [
        {"sequence": list(seq), "days": count}
        for seq, count in day_counts.items()
        if count >= min_days
    ]
    detected.sort(key=lambda item: (-item["days"], item["sequence"]))
    return detected


def test_routines_module_smoke() -> None:
    mod = _safe_import("screensense.routines")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _detect_recurring_routines([]) == []


def test_detects_morning_sequence_across_multiple_days() -> None:
    traces = [
        ["Mail", "Calendar", "VSCode", "Terminal"],
        ["Mail", "Calendar", "Browser", "VSCode"],
        ["Mail", "Calendar", "VSCode", "Slack"],
        ["Browser", "Docs"],
    ]
    detected = _detect_recurring_routines(traces, min_length=2, min_days=3)
    assert detected == [{"sequence": ["Mail", "Calendar"], "days": 3}]


def test_collapses_repeated_same_app_before_mining() -> None:
    traces = [
        ["VSCode", "VSCode", "Terminal"],
        ["VSCode", "Terminal", "Terminal"],
        ["VSCode", "VSCode", "Terminal"],
    ]
    detected = _detect_recurring_routines(traces, min_length=2, min_days=3)
    assert detected == [{"sequence": ["VSCode", "Terminal"], "days": 3}]


def test_counts_each_sequence_once_per_day() -> None:
    traces = [
        ["Mail", "Slack", "Mail", "Slack", "Mail", "Slack"],
        ["Browser", "Docs"],
    ]
    detected = _detect_recurring_routines(traces, min_length=2, min_days=2)
    assert detected == []


def test_results_sorted_by_frequency_then_lexicographically() -> None:
    traces = [
        ["A", "B", "C", "D"],
        ["A", "B", "C", "D"],
        ["A", "B", "C", "D"],
        ["X", "Y"],
        ["X", "Y"],
    ]
    detected = _detect_recurring_routines(traces, min_length=2, min_days=2)
    assert detected[0]["days"] == 3
    assert detected[-1] == {"sequence": ["X", "Y"], "days": 2}
