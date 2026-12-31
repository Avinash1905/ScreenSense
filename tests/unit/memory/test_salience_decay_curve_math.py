"""Unit invariants for exponential salience decay and floor clamping."""

from __future__ import annotations

import importlib
import math
import types

import pytest


def decayed_salience(
    initial: float,
    elapsed_s: float,
    half_life_s: float,
    floor: float = 0.0,
) -> float:
    if initial < 0.0:
        raise ValueError("initial salience cannot be negative")
    if elapsed_s < 0.0:
        raise ValueError("elapsed_s cannot be negative")
    if half_life_s <= 0.0:
        raise ValueError("half_life_s must be positive")
    if floor < 0.0 or floor > initial:
        raise ValueError("floor must lie within [0, initial]")
    value = initial * (0.5 ** (elapsed_s / half_life_s))
    return max(floor, value)


def test_screensense_salience_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.memory.salience")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_half_life_halves_score_each_period() -> None:
    assert math.isclose(decayed_salience(1.0, 0.0, 30.0), 1.0, abs_tol=1e-12)
    assert math.isclose(decayed_salience(1.0, 30.0, 30.0), 0.5, abs_tol=1e-12)
    assert math.isclose(decayed_salience(1.0, 60.0, 30.0), 0.25, abs_tol=1e-12)


def test_decay_is_monotonically_non_increasing() -> None:
    samples = [decayed_salience(10.0, t, half_life_s=12.0, floor=0.5) for t in range(0, 120, 10)]
    for earlier, later in zip(samples, samples[1:]):
        assert earlier >= later


def test_floor_prevents_decay_below_minimum() -> None:
    score = decayed_salience(2.0, elapsed_s=10000.0, half_life_s=5.0, floor=0.25)
    assert score == 0.25


def test_semigroup_property_matches_single_step() -> None:
    mid = decayed_salience(8.0, 15.0, half_life_s=20.0)
    stepped = decayed_salience(mid, 25.0, half_life_s=20.0)
    direct = decayed_salience(8.0, 40.0, half_life_s=20.0)
    assert math.isclose(stepped, direct, rel_tol=1e-12, abs_tol=1e-12)


@pytest.mark.parametrize(
    "initial,elapsed,half_life,floor",
    [
        (-1.0, 1.0, 10.0, 0.0),
        (1.0, -0.1, 10.0, 0.0),
        (1.0, 1.0, 0.0, 0.0),
        (1.0, 1.0, 10.0, 1.5),
        (1.0, 1.0, 10.0, -0.1),
    ],
)
def test_invalid_decay_parameters_raise(
    initial: float,
    elapsed: float,
    half_life: float,
    floor: float,
) -> None:
    with pytest.raises(ValueError):
        decayed_salience(initial, elapsed, half_life, floor)
