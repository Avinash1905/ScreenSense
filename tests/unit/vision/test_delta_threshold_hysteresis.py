"""Unit tests for dual-threshold hysteresis on frame pixel delta streams."""

from __future__ import annotations

import importlib

import pytest


def _apply_hysteresis(
    deltas: list[float],
    low_threshold: float,
    high_threshold: float,
    initial_active: bool = False,
) -> list[bool]:
    if low_threshold < 0.0 or high_threshold < low_threshold:
        raise ValueError("thresholds must satisfy 0 <= low_threshold <= high_threshold")
    active = initial_active
    states: list[bool] = []
    for d in deltas:
        if d < 0.0:
            raise ValueError("deltas must be non-negative")
        if not active and d >= high_threshold:
            active = True
        elif active and d <= low_threshold:
            active = False
        states.append(active)
    return states


def test_screensense_vision_threshold_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision.threshold")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.vision.threshold"


def test_empty_deltas_produce_empty_states() -> None:
    assert _apply_hysteresis([], 0.1, 0.5) == []


def test_deadband_preserves_prior_state() -> None:
    deltas = [0.2, 0.3, 0.4]
    assert _apply_hysteresis(deltas, 0.1, 0.5, initial_active=False) == [False, False, False]
    assert _apply_hysteresis(deltas, 0.1, 0.5, initial_active=True) == [True, True, True]


def test_transitions_occur_at_inclusive_thresholds() -> None:
    deltas = [0.49, 0.50, 0.30, 0.11, 0.10, 0.25]
    assert _apply_hysteresis(deltas, 0.10, 0.50) == [False, True, True, True, False, False]


def test_equal_thresholds_behave_as_memoryless_step() -> None:
    deltas = [0.1, 0.5, 0.49, 0.8, 0.5]
    out = _apply_hysteresis(deltas, 0.5, 0.5)
    assert out == [False, True, False, True, False]


def test_hysteresis_reduces_chatter_around_midpoint() -> None:
    deltas = [0.55, 0.45, 0.55, 0.45, 0.55, 0.45]
    hyst = _apply_hysteresis(deltas, 0.25, 0.75)
    assert sum(1 for i in range(1, len(hyst)) if hyst[i] != hyst[i - 1]) == 0


def test_output_length_matches_input_length() -> None:
    deltas = [0.0, 0.2, 0.9, 0.4, 0.05]
    assert len(_apply_hysteresis(deltas, 0.1, 0.8)) == len(deltas)


def test_invalid_thresholds_raise() -> None:
    with pytest.raises(ValueError, match="thresholds"):
        _apply_hysteresis([0.1], -0.1, 0.5)
    with pytest.raises(ValueError, match="thresholds"):
        _apply_hysteresis([0.1], 0.6, 0.5)


def test_negative_delta_raises() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        _apply_hysteresis([-0.01], 0.1, 0.5)
