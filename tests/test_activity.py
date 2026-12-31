"""Tests for activity sessions, idle detection, and focus scoring."""

from __future__ import annotations

from screensense.api.app import ScreenSenseState
from screensense.api.routes_insights import compute_focus_summary


def test_focus_summary_empty_state() -> None:
    state = ScreenSenseState()
    result = compute_focus_summary(state)
    assert result["focus_score"] == 0.0
    assert result["total_active_seconds"] == 0.0
    assert result["context_switches"] == 0
    assert result["top_apps"] == {}


def test_focus_summary_detects_context_switch_and_idle_gap() -> None:
    state = ScreenSenseState(
        frames=[
            {"frame_id": "1", "timestamp": 100.0, "app_name": "VSCode"},
            {"frame_id": "2", "timestamp": 220.0, "app_name": "VSCode"},
            {"frame_id": "3", "timestamp": 300.0, "app_name": "Slack"},
            # Idle gap > 300s should not count toward active time
            {"frame_id": "4", "timestamp": 1500.0, "app_name": "VSCode"},
        ]
    )
    result = compute_focus_summary(state, idle_gap_seconds=300.0)
    assert result["total_active_seconds"] == 200.0
    assert result["context_switches"] == 1
    assert result["top_apps"]["VSCode"] == 3
    assert result["top_apps"]["Slack"] == 1
    assert 0.0 < result["focus_score"] <= 100.0


def test_focus_summary_deep_work_minutes() -> None:
    state = ScreenSenseState(
        frames=[
            {"frame_id": f"f{i}", "timestamp": i * 240.0, "app_name": "VSCode"}
            for i in range(5)
        ]
    )
    result = compute_focus_summary(state, idle_gap_seconds=300.0)
    assert result["deep_work_minutes"] == 16.0
    assert result["context_switches"] == 0
    assert result["focus_score"] >= 90.0
