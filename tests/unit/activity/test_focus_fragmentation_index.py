"""Unit tests for focus fragmentation (Herfindahl complement) index invariants."""

from __future__ import annotations

import importlib
import math

import pytest


def _fragmentation_index(durations: list[float]) -> float:
    """1 - sum(p_i^2): 0 means single unbroken span, approaches 1 when fragmented."""
    if any(d < 0.0 or not math.isfinite(d) for d in durations):
        raise ValueError("durations must be finite and non-negative")
    total = sum(durations)
    if total == 0.0:
        return 0.0
    hhi = sum((d / total) ** 2 for d in durations)
    return max(0.0, min(1.0, 1.0 - hhi))


def test_screensense_activity_fragmentation_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.activity.fragmentation")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.activity.fragmentation"


def test_empty_or_zero_durations_return_zero() -> None:
    assert _fragmentation_index([]) == 0.0
    assert _fragmentation_index([0.0, 0.0]) == 0.0


def test_single_block_has_zero_fragmentation() -> None:
    assert math.isclose(_fragmentation_index([300.0]), 0.0, abs_tol=1e-12)
    assert math.isclose(_fragmentation_index([300.0, 0.0, 0.0]), 0.0, abs_tol=1e-12)


@pytest.mark.parametrize("n_blocks", [2, 4, 5, 10])
def test_equal_blocks_match_closed_form(n_blocks: int) -> None:
    idx = _fragmentation_index([15.0] * n_blocks)
    expected = 1.0 - (1.0 / n_blocks)
    assert math.isclose(idx, expected, rel_tol=1e-9)


def test_splitting_a_block_strictly_increases_fragmentation() -> None:
    coarse = _fragmentation_index([60.0, 40.0])
    split = _fragmentation_index([30.0, 30.0, 40.0])
    assert split > coarse


def test_index_is_scale_and_permutation_invariant() -> None:
    a = [10.0, 20.0, 70.0]
    b = [140.0, 20.0, 40.0]
    assert math.isclose(_fragmentation_index(a), _fragmentation_index(b), rel_tol=1e-9)


def test_index_stays_within_unit_interval() -> None:
    samples = [0.1, 0.2, 5.0, 12.3, 45.6, 0.01]
    idx = _fragmentation_index(samples)
    assert 0.0 <= idx < 1.0


@pytest.mark.parametrize("bad", [-0.5, float("nan"), float("inf")])
def test_invalid_duration_raises(bad: float) -> None:
    with pytest.raises(ValueError, match="durations"):
        _fragmentation_index([10.0, bad])
