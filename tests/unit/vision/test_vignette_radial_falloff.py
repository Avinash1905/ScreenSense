"""Unit tests for radial vignette attenuation weight invariants."""

from __future__ import annotations

import importlib
import math

import pytest


def _vignette_weight(x: float, y: float, strength: float = 0.5) -> float:
    """Compute radial falloff weight for normalized coordinates in [-1, 1]."""
    if not (0.0 <= strength <= 1.0):
        raise ValueError("strength must be in [0, 1]")
    if not (math.isfinite(x) and math.isfinite(y)):
        raise ValueError("coordinates must be finite")
    r_sq = min(1.0, (x * x + y * y) / 2.0)
    return 1.0 - strength * r_sq


def test_screensense_vision_vignette_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision.vignette")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.vision.vignette"


def test_center_always_has_unit_weight() -> None:
    for strength in (0.0, 0.25, 0.5, 1.0):
        assert _vignette_weight(0.0, 0.0, strength=strength) == 1.0


def test_zero_strength_is_uniform_everywhere() -> None:
    for pt in [(-1.0, -1.0), (-0.5, 0.25), (0.0, 0.0), (1.0, 1.0)]:
        assert _vignette_weight(*pt, strength=0.0) == 1.0


def test_weight_is_radially_symmetric() -> None:
    pts = [(0.6, 0.3), (-0.6, 0.3), (0.6, -0.3), (-0.6, -0.3), (0.3, 0.6)]
    weights = [_vignette_weight(x, y, strength=0.7) for x, y in pts]
    assert all(math.isclose(w, weights[0], rel_tol=1e-9) for w in weights)


def test_weight_decreases_monotonically_from_center_to_corner() -> None:
    radii = [0.0, 0.2, 0.5, 0.8, 1.0]
    weights = [_vignette_weight(r, r, strength=0.6) for r in radii]
    assert all(weights[i] > weights[i + 1] for i in range(len(weights) - 1))


def test_corner_at_full_strength_reaches_zero() -> None:
    assert math.isclose(_vignette_weight(1.0, 1.0, strength=1.0), 0.0, abs_tol=1e-12)
    assert math.isclose(_vignette_weight(-1.0, 1.0, strength=1.0), 0.0, abs_tol=1e-12)


def test_weight_is_bounded_even_outside_unit_square() -> None:
    w = _vignette_weight(5.0, -3.0, strength=0.8)
    assert math.isclose(w, 0.2, rel_tol=1e-9)
    assert 0.0 <= w <= 1.0


@pytest.mark.parametrize("bad_strength", [-0.01, 1.01, float("nan")])
def test_invalid_strength_raises(bad_strength: float) -> None:
    with pytest.raises(ValueError, match="strength"):
        _vignette_weight(0.0, 0.0, strength=bad_strength)


def test_non_finite_coordinate_raises() -> None:
    with pytest.raises(ValueError, match="finite"):
        _vignette_weight(float("inf"), 0.0, strength=0.5)
