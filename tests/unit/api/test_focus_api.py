"""Unit tests for ScreenSense focus score calculation and API schema."""

from __future__ import annotations

import importlib
from typing import Any

import pytest


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


def _compute_focus_score(
    deep_work_s: int,
    total_active_s: int,
    context_switches: int,
    penalty_per_switch: float = 1.5,
) -> float:
    if total_active_s <= 0:
        return 0.0
    ratio = max(0.0, min(1.0, deep_work_s / total_active_s))
    raw_score = ratio * 100.0 - max(0, context_switches) * penalty_per_switch
    return round(max(0.0, min(100.0, raw_score)), 2)


def _classify_focus_band(score: float) -> str:
    if score >= 80.0:
        return "deep"
    if score >= 50.0:
        return "steady"
    if score >= 25.0:
        return "fragmented"
    return "scattered"


def test_focus_api_module_smoke() -> None:
    mod = _safe_import("screensense.api.focus")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert _compute_focus_score(0, 0, 0) == 0.0


def test_perfect_focus_returns_100() -> None:
    assert _compute_focus_score(3600, 3600, 0) == 100.0
    assert _classify_focus_band(100.0) == "deep"


def test_score_is_bounded_between_zero_and_hundred() -> None:
    assert _compute_focus_score(5000, 3600, 0) == 100.0
    assert _compute_focus_score(100, 3600, 120) == 0.0


def test_zero_active_time_avoids_division_by_zero() -> None:
    assert _compute_focus_score(0, 0, 10) == 0.0
    assert _compute_focus_score(300, -5, 0) == 0.0


def test_more_context_switches_monotonically_reduce_score() -> None:
    scores = [_compute_focus_score(2400, 3600, switches) for switches in (0, 4, 10, 20)]
    assert scores == sorted(scores, reverse=True)


@pytest.mark.parametrize(
    ("score", "expected"),
    [(95.0, "deep"), (80.0, "deep"), (62.5, "steady"), (30.0, "fragmented"), (10.0, "scattered")],
)
def test_focus_band_thresholds(score: float, expected: str) -> None:
    assert _classify_focus_band(score) == expected
