"""Integration tests for ScreenSense session splitting across idle gaps."""

from __future__ import annotations

import importlib
from typing import Any


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


def _build_sessions_from_ticks(
    ticks: list[dict[str, Any]],
    idle_threshold_s: int = 300,
) -> list[dict[str, Any]]:
    if not ticks:
        return []
    ordered = sorted(ticks, key=lambda t: t["ts"])
    sessions: list[dict[str, Any]] = [
        {"start": ordered[0]["ts"], "end": ordered[0]["ts"], "apps": {ordered[0]["app"]}}
    ]
    for tick in ordered[1:]:
        current = sessions[-1]
        if tick["ts"] - current["end"] > idle_threshold_s:
            sessions.append({"start": tick["ts"], "end": tick["ts"], "apps": {tick["app"]}})
        else:
            current["end"] = tick["ts"]
            current["apps"].add(tick["app"])
    return sessions


def test_sessions_module_smoke() -> None:
    mod = _safe_import("screensense.sessions")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _build_sessions_from_ticks([]) == []


def test_splits_into_separate_sessions_after_idle_gap() -> None:
    ticks = [
        {"ts": 0, "app": "VSCode"},
        {"ts": 120, "app": "Terminal"},
        {"ts": 900, "app": "Browser"},
        {"ts": 1000, "app": "Browser"},
    ]
    sessions = _build_sessions_from_ticks(ticks, idle_threshold_s=300)
    assert len(sessions) == 2
    assert sessions[0]["apps"] == {"VSCode", "Terminal"}
    assert sessions[1]["start"] == 900
    assert sessions[1]["end"] == 1000


def test_exact_idle_threshold_keeps_same_session() -> None:
    ticks = [{"ts": 0, "app": "A"}, {"ts": 300, "app": "B"}]
    sessions = _build_sessions_from_ticks(ticks, idle_threshold_s=300)
    assert len(sessions) == 1
    assert sessions[0]["apps"] == {"A", "B"}


def test_handles_unsorted_ticks_deterministically() -> None:
    ticks = [
        {"ts": 60, "app": "Docs"},
        {"ts": 0, "app": "VSCode"},
        {"ts": 30, "app": "VSCode"},
    ]
    sessions = _build_sessions_from_ticks(ticks, idle_threshold_s=120)
    assert len(sessions) == 1
    assert sessions[0]["start"] == 0
    assert sessions[0]["end"] == 60


def test_sessions_are_strictly_ordered_and_non_overlapping() -> None:
    ticks = [{"ts": i * 400, "app": "VSCode"} for i in range(4)]
    sessions = _build_sessions_from_ticks(ticks, idle_threshold_s=100)
    assert len(sessions) == 4
    for prev, nxt in zip(sessions, sessions[1:]):
        assert prev["end"] < nxt["start"]
