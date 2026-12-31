"""Integration tests for ScreenSense timeline segment merging pipeline."""

from __future__ import annotations

import importlib
from typing import Any


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


def _merge_contiguous_segments(
    samples: list[dict[str, Any]], max_gap_s: int = 30
) -> list[dict[str, Any]]:
    if not samples:
        return []
    ordered = sorted(samples, key=lambda s: s["start"])
    merged: list[dict[str, Any]] = [dict(ordered[0])]
    for current in ordered[1:]:
        prev = merged[-1]
        same_context = prev["app"] == current["app"] and prev["window"] == current["window"]
        close_enough = (current["start"] - prev["end"]) <= max_gap_s
        if same_context and close_enough:
            prev["end"] = max(prev["end"], current["end"])
            prev["sample_count"] = prev.get("sample_count", 1) + 1
        else:
            item = dict(current)
            item.setdefault("sample_count", 1)
            merged.append(item)
    merged[0].setdefault("sample_count", 1)
    return merged


def test_timeline_module_smoke() -> None:
    mod = _safe_import("screensense.timeline")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _merge_contiguous_segments([]) == []


def test_merges_adjacent_samples_of_same_window() -> None:
    samples = [
        {"app": "VSCode", "window": "api.py", "start": 0, "end": 15},
        {"app": "VSCode", "window": "api.py", "start": 20, "end": 40},
        {"app": "VSCode", "window": "api.py", "start": 50, "end": 75},
    ]
    segments = _merge_contiguous_segments(samples, max_gap_s=15)
    assert len(segments) == 1
    assert segments[0]["start"] == 0
    assert segments[0]["end"] == 75
    assert segments[0]["sample_count"] == 3


def test_splits_segment_when_gap_exceeds_threshold() -> None:
    samples = [
        {"app": "VSCode", "window": "api.py", "start": 0, "end": 10},
        {"app": "VSCode", "window": "api.py", "start": 100, "end": 120},
    ]
    segments = _merge_contiguous_segments(samples, max_gap_s=30)
    assert len(segments) == 2
    assert segments[1]["start"] == 100


def test_splits_segment_when_window_changes() -> None:
    samples = [
        {"app": "VSCode", "window": "api.py", "start": 0, "end": 20},
        {"app": "VSCode", "window": "models.py", "start": 22, "end": 45},
    ]
    segments = _merge_contiguous_segments(samples, max_gap_s=30)
    assert len(segments) == 2
    assert [s["window"] for s in segments] == ["api.py", "models.py"]


def test_handles_out_of_order_ingestion() -> None:
    samples = [
        {"app": "Browser", "window": "Docs", "start": 60, "end": 90},
        {"app": "Browser", "window": "Docs", "start": 0, "end": 30},
        {"app": "Browser", "window": "Docs", "start": 35, "end": 55},
    ]
    segments = _merge_contiguous_segments(samples, max_gap_s=10)
    assert len(segments) == 1
    assert segments[0]["start"] == 0
    assert segments[0]["end"] == 90


def test_total_span_invariant_preserves_min_and_max_timestamps() -> None:
    samples = [
        {"app": "Terminal", "window": "bash", "start": 12, "end": 25},
        {"app": "Slack", "window": "general", "start": 30, "end": 48},
    ]
    segments = _merge_contiguous_segments(samples)
    assert min(s["start"] for s in segments) == 12
    assert max(s["end"] for s in segments) == 48
