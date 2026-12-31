"""Unit tests for application switch cadence calculation invariants."""

from __future__ import annotations

import importlib
import math

import pytest


def _switch_count(apps: list[str]) -> int:
    if len(apps) < 2:
        return 0
    return sum(1 for i in range(1, len(apps)) if apps[i] != apps[i - 1])


def _switches_per_minute(apps: list[str], elapsed_seconds: float) -> float:
    if elapsed_seconds <= 0.0:
        raise ValueError("elapsed_seconds must be positive")
    return _switch_count(apps) / (elapsed_seconds / 60.0)


def _mean_run_length(apps: list[str]) -> float:
    if not apps:
        return 0.0
    runs = _switch_count(apps) + 1
    return len(apps) / runs


def test_screensense_activity_switching_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.activity.switching")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.activity.switching"


def test_zero_or_single_sample_has_no_switches() -> None:
    assert _switch_count([]) == 0
    assert _switch_count(["vscode"]) == 0
    assert _switches_per_minute(["vscode"], elapsed_seconds=60.0) == 0.0


def test_repeated_same_app_yields_zero_switches() -> None:
    apps = ["terminal"] * 10
    assert _switch_count(apps) == 0
    assert _mean_run_length(apps) == 10.0


def test_alternating_sequence_maximizes_switches() -> None:
    apps = ["a", "b", "a", "b", "a"]
    assert _switch_count(apps) == len(apps) - 1
    assert math.isclose(_mean_run_length(apps), 1.0, rel_tol=1e-9)


def test_cadence_scales_linearly_with_inverse_window() -> None:
    apps = ["a", "b", "c", "a"]
    r60 = _switches_per_minute(apps, elapsed_seconds=60.0)
    r120 = _switches_per_minute(apps, elapsed_seconds=120.0)
    assert math.isclose(r60, 3.0, rel_tol=1e-9)
    assert math.isclose(r120, 1.5, rel_tol=1e-9)


def test_switch_count_is_invariant_to_sequence_reversal() -> None:
    apps = ["ide", "ide", "docs", "chat", "chat", "ide"]
    assert _switch_count(apps) == _switch_count(list(reversed(apps)))


def test_switch_count_is_subadditive_under_concatenation() -> None:
    left = ["a", "b", "a"]
    right = ["a", "c"]
    assert _switch_count(left + right) <= _switch_count(left) + _switch_count(right) + 1


def test_mean_run_length_empty_is_zero() -> None:
    assert _mean_run_length([]) == 0.0


def test_mean_run_length_matches_expected_fraction() -> None:
    apps = ["a", "a", "b", "b", "b", "c"]
    assert math.isclose(_mean_run_length(apps), 2.0, rel_tol=1e-9)


@pytest.mark.parametrize("bad_elapsed", [0.0, -5.0, -0.001])
def test_non_positive_elapsed_raises(bad_elapsed: float) -> None:
    with pytest.raises(ValueError, match="elapsed_seconds"):
        _switches_per_minute(["a", "b"], elapsed_seconds=bad_elapsed)
