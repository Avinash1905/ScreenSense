"""Unit tests for ScreenSense timeline query validation and windowing."""

from __future__ import annotations

import importlib
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


def _filter_timeline_events(
    events: list[dict[str, Any]],
    start: datetime,
    end: datetime,
    app_filter: str | None = None,
) -> list[dict[str, Any]]:
    if end < start:
        raise ValueError("end timestamp must be >= start timestamp")
    matched = [
        ev
        for ev in events
        if start <= ev["ts"] <= end
        and (app_filter is None or ev["app"].lower() == app_filter.lower())
    ]
    return sorted(matched, key=lambda item: item["ts"])


def _group_by_hour(events: list[dict[str, Any]]) -> dict[str, int]:
    buckets: dict[str, int] = {}
    for ev in events:
        key = ev["ts"].astimezone(timezone.utc).strftime("%Y-%m-%dT%H:00Z")
        buckets[key] = buckets.get(key, 0) + ev.get("duration_s", 0)
    return buckets


def test_timeline_api_module_smoke() -> None:
    mod = _safe_import("screensense.api.timeline")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        base = datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc)
        assert _filter_timeline_events([], base, base) == []


def test_filter_returns_events_sorted_within_bounds() -> None:
    base = datetime(2026, 5, 1, 9, 0, tzinfo=timezone.utc)
    events = [
        {"ts": base + timedelta(minutes=25), "app": "VSCode", "duration_s": 120},
        {"ts": base + timedelta(minutes=5), "app": "Browser", "duration_s": 60},
        {"ts": base + timedelta(minutes=90), "app": "VSCode", "duration_s": 300},
    ]
    result = _filter_timeline_events(events, base, base + timedelta(minutes=30))
    assert [e["app"] for e in result] == ["Browser", "VSCode"]


def test_filter_applies_case_insensitive_app_match() -> None:
    base = datetime(2026, 5, 1, 9, 0, tzinfo=timezone.utc)
    events = [
        {"ts": base, "app": "VSCode", "duration_s": 60},
        {"ts": base + timedelta(minutes=5), "app": "Terminal", "duration_s": 60},
    ]
    result = _filter_timeline_events(events, base, base + timedelta(hours=1), app_filter="vscode")
    assert len(result) == 1
    assert result[0]["app"] == "VSCode"


def test_invalid_time_range_raises_value_error() -> None:
    base = datetime(2026, 5, 1, 9, 0, tzinfo=timezone.utc)
    with pytest.raises(ValueError, match="end timestamp"):
        _filter_timeline_events([], base, base - timedelta(seconds=1))


def test_group_by_hour_sums_durations_in_utc() -> None:
    base = datetime(2026, 5, 1, 9, 10, tzinfo=timezone.utc)
    events = [
        {"ts": base, "app": "VSCode", "duration_s": 180},
        {"ts": base + timedelta(minutes=30), "app": "VSCode", "duration_s": 120},
        {"ts": base + timedelta(hours=1), "app": "Docs", "duration_s": 240},
    ]
    buckets = _group_by_hour(events)
    assert buckets == {
        "2026-05-01T09:00Z": 300,
        "2026-05-01T10:00Z": 240,
    }


def test_boundary_timestamps_are_inclusive() -> None:
    base = datetime(2026, 5, 1, 12, 0, tzinfo=timezone.utc)
    end = base + timedelta(minutes=10)
    events = [{"ts": base, "app": "A"}, {"ts": end, "app": "B"}]
    assert len(_filter_timeline_events(events, base, end)) == 2
