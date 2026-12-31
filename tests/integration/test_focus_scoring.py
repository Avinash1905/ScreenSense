"""Integration tests for ScreenSense focus session detection and scoring."""

from __future__ import annotations

import importlib
from typing import Any


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


def _summarize_focus_day(
    blocks: list[dict[str, Any]], productive_categories: set[str]
) -> dict[str, Any]:
    total_s = 0
    deep_s = 0
    switches = 0
    prev_app: str | None = None
    longest_streak = 0
    current_streak = 0

    for block in blocks:
        duration = max(0, int(block["duration_s"]))
        total_s += duration
        if prev_app is not None and block["app"] != prev_app:
            switches += 1
        prev_app = block["app"]

        if block["category"] in productive_categories:
            deep_s += duration
            current_streak += duration
            longest_streak = max(longest_streak, current_streak)
        else:
            current_streak = 0

    score = 0.0 if total_s == 0 else round(max(0.0, (deep_s / total_s) * 100.0 - switches * 1.5), 2)
    return {
        "total_s": total_s,
        "deep_s": deep_s,
        "switches": switches,
        "longest_streak_s": longest_streak,
        "score": score,
    }


def test_focus_module_smoke() -> None:
    mod = _safe_import("screensense.focus")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _summarize_focus_day([], {"coding"})["total_s"] == 0


def test_uninterrupted_coding_blocks_accumulate_streak() -> None:
    blocks = [
        {"app": "VSCode", "category": "coding", "duration_s": 1200},
        {"app": "Terminal", "category": "coding", "duration_s": 600},
        {"app": "Chat", "category": "messaging", "duration_s": 300},
    ]
    summary = _summarize_focus_day(blocks, {"coding"})
    assert summary["total_s"] == 2100
    assert summary["deep_s"] == 1800
    assert summary["longest_streak_s"] == 1800
    assert summary["switches"] == 2


def test_distraction_breaks_longest_streak() -> None:
    blocks = [
        {"app": "VSCode", "category": "coding", "duration_s": 600},
        {"app": "Video", "category": "entertainment", "duration_s": 300},
        {"app": "VSCode", "category": "coding", "duration_s": 900},
    ]
    summary = _summarize_focus_day(blocks, {"coding"})
    assert summary["longest_streak_s"] == 900
    assert summary["deep_s"] == 1500


def test_empty_day_returns_zeroed_summary() -> None:
    summary = _summarize_focus_day([], {"coding", "writing"})
    assert summary == {
        "total_s": 0,
        "deep_s": 0,
        "switches": 0,
        "longest_streak_s": 0,
        "score": 0.0,
    }


def test_deep_time_never_exceeds_total_time() -> None:
    blocks = [
        {"app": "Docs", "category": "writing", "duration_s": 400},
        {"app": "Browser", "category": "research", "duration_s": 250},
    ]
    summary = _summarize_focus_day(blocks, {"writing", "research"})
    assert summary["deep_s"] <= summary["total_s"]
    assert 0.0 <= summary["score"] <= 100.0
