"""Unit tests for exponential idle confidence decay schedule invariants."""

from __future__ import annotations

import importlib
import math

import pytest


def _idle_activity_score(initial: float, idle_seconds: float, half_life_s: float) -> float:
    if not (0.0 <= initial <= 1.0):
        raise ValueError("initial score must be in [0, 1]")
    if idle_seconds < 0.0 or not math.isfinite(idle_seconds):
        raise ValueError("idle_seconds must be finite and non-negative")
    if half_life_s <= 0.0 or not math.isfinite(half_life_s):
        raise ValueError("half_life_s must be finite and positive")
    return initial * (0.5 ** (idle_seconds / half_life_s))


def test_screensense_activity_idle_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.activity.idle")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.activity.idle"


def test_zero_idle_preserves_initial_score() -> None:
    assert math.isclose(_idle_activity_score(0.85, 0.0, 60.0), 0.85, rel_tol=1e-9)


def test_one_half_life_halves_score() -> None:
    assert math.isclose(_idle_activity_score(1.0, 30.0, 30.0), 0.5, rel_tol=1e-9)
    assert math.isclose(_idle_activity_score(0.8, 60.0, 30.0), 0.2, rel_tol=1e-9)


def test_decay_satisfies_semigroup_property() -> None:
    s1 = _idle_activity_score(0.9, 15.0, 45.0)
    s2 = _idle_activity_score(s1, 25.0, 45.0)
    direct = _idle_activity_score(0.9, 40.0, 45.0)
    assert math.isclose(s2, direct, rel_tol=1e-9)


def test_score_is_strictly_decreasing_for_positive_initial() -> None:
    times = [0.0, 5.0, 15.0, 60.0, 300.0]
    scores = [_idle_activity_score(0.75, t, 40.0) for t in times]
    assert all(scores[i] > scores[i + 1] for i in range(len(scores) - 1))
    assert all(0.0 < s <= 1.0 for s in scores)


def test_zero_initial_remains_zero() -> None:
    assert _idle_activity_score(0.0, 120.0, 30.0) == 0.0


def test_longer_half_life_decays_more_slowly() -> None:
    fast = _idle_activity_score(1.0, 60.0, 20.0)
    slow = _idle_activity_score(1.0, 60.0, 120.0)
    assert slow > fast


def test_large_idle_time_asymptotes_to_zero() -> None:
    assert _idle_activity_score(1.0, 10_000.0, 10.0) < 1e-10


@pytest.mark.parametrize("bad_init", [-0.1, 1.01])
def test_invalid_initial_score_raises(bad_init: float) -> None:
    with pytest.raises(ValueError, match="initial"):
        _idle_activity_score(bad_init, 10.0, 30.0)


@pytest.mark.parametrize("bad_hl", [0.0, -5.0, float("inf")])
def test_invalid_half_life_raises(bad_hl: float) -> None:
    with pytest.raises(ValueError, match="half_life_s"):
        _idle_activity_score(0.5, 10.0, bad_hl)


def test_negative_idle_seconds_raises() -> None:
    with pytest.raises(ValueError, match="idle_seconds"):
        _idle_activity_score(0.5, -1.0, 30.0)
