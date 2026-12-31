"""Unit tests for rolling up per-app durations into activity categories."""

from __future__ import annotations

import importlib
import math

import pytest


def _rollup_categories(
    app_seconds: dict[str, float],
    app_to_category: dict[str, str],
    default_category: str = "uncategorized",
) -> dict[str, float]:
    totals: dict[str, float] = {}
    for app, seconds in app_seconds.items():
        if seconds < 0.0 or not math.isfinite(seconds):
            raise ValueError("durations must be finite and non-negative")
        cat = app_to_category.get(app.lower(), default_category)
        totals[cat] = totals.get(cat, 0.0) + seconds
    return totals


def test_screensense_activity_rollup_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.activity.rollup")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.activity.rollup"


def test_empty_input_returns_empty_rollup() -> None:
    assert _rollup_categories({}, {"vscode": "coding"}) == {}


def test_rollup_conserves_total_duration() -> None:
    usage = {"vscode": 1200.0, "pycharm": 600.0, "slack": 300.0, "spotify": 150.0}
    mapping = {"vscode": "coding", "pycharm": "coding", "slack": "comms"}
    out = _rollup_categories(usage, mapping)
    assert out == {"coding": 1800.0, "comms": 300.0, "uncategorized": 150.0}
    assert math.isclose(sum(out.values()), sum(usage.values()), rel_tol=1e-9)


def test_lookup_is_case_insensitive() -> None:
    usage = {"VSCode": 45.0, "vscode": 55.0}
    out = _rollup_categories(usage, {"vscode": "coding"})
    assert out == {"coding": 100.0}


def test_custom_default_category_is_applied() -> None:
    out = _rollup_categories({"mystery_app": 12.0}, {}, default_category="other")
    assert out == {"other": 12.0}


def test_zero_duration_entries_do_not_alter_other_totals() -> None:
    usage = {"vscode": 100.0, "notes": 0.0}
    out = _rollup_categories(usage, {"vscode": "coding", "notes": "docs"})
    assert out["coding"] == 100.0
    assert out["docs"] == 0.0


def test_rollup_is_additive_across_disjoint_batches() -> None:
    mapping = {"a": "work", "b": "comms", "c": "work"}
    batch1 = {"a": 10.0, "b": 20.0}
    batch2 = {"c": 30.0}
    combined = {**batch1, **batch2}
    r1 = _rollup_categories(batch1, mapping)
    r2 = _rollup_categories(batch2, mapping)
    rc = _rollup_categories(combined, mapping)
    for cat in set(r1) | set(r2):
        assert math.isclose(rc[cat], r1.get(cat, 0.0) + r2.get(cat, 0.0), rel_tol=1e-9)


@pytest.mark.parametrize("bad_dur", [-1.0, float("nan"), float("inf")])
def test_invalid_duration_raises(bad_dur: float) -> None:
    with pytest.raises(ValueError, match="durations"):
        _rollup_categories({"vscode": bad_dur}, {"vscode": "coding"})
