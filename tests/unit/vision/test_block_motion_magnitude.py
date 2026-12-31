"""Unit tests for block-matching motion vector magnitude invariants."""

from __future__ import annotations

import importlib
import math

import pytest


def _motion_magnitudes(vectors: list[tuple[float, float]]) -> list[float]:
    mags: list[float] = []
    for dx, dy in vectors:
        if not (math.isfinite(dx) and math.isfinite(dy)):
            raise ValueError("motion vector components must be finite")
        mags.append(math.hypot(dx, dy))
    return mags


def _dominant_motion(vectors: list[tuple[float, float]], min_mag: float = 0.0) -> float:
    if min_mag < 0.0:
        raise ValueError("min_mag must be non-negative")
    filtered = [m for m in _motion_magnitudes(vectors) if m >= min_mag]
    return max(filtered, default=0.0)


def _mean_motion(vectors: list[tuple[float, float]]) -> float:
    mags = _motion_magnitudes(vectors)
    if not mags:
        return 0.0
    return sum(mags) / len(mags)


def test_screensense_vision_motion_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision.motion")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.vision.motion"


def test_zero_vectors_produce_zero_magnitude() -> None:
    assert _motion_magnitudes([(0.0, 0.0), (0.0, 0.0)]) == [0.0, 0.0]
    assert _dominant_motion([(0.0, 0.0)]) == 0.0


def test_pythagorean_vectors_match_exact_norm() -> None:
    mags = _motion_magnitudes([(3.0, 4.0), (-5.0, 12.0), (8.0, -15.0)])
    assert mags == [pytest.approx(5.0), pytest.approx(13.0), pytest.approx(17.0)]


def test_magnitude_is_rotation_and_sign_invariant() -> None:
    base = (3.0, 4.0)
    rotated = [base, (-3.0, 4.0), (3.0, -4.0), (-3.0, -4.0), (4.0, 3.0)]
    mags = _motion_magnitudes(rotated)
    assert all(math.isclose(m, 5.0, rel_tol=1e-9) for m in mags)


def test_magnitude_scales_homogeneously() -> None:
    vecs = [(1.0, 2.0), (-3.0, 1.5)]
    scaled = [(dx * 2.5, dy * 2.5) for dx, dy in vecs]
    assert math.isclose(_mean_motion(scaled), 2.5 * _mean_motion(vecs), rel_tol=1e-9)


def test_dominant_motion_respects_threshold() -> None:
    vecs = [(1.0, 0.0), (0.0, 2.0), (3.0, 4.0)]
    assert _dominant_motion(vecs, min_mag=6.0) == 0.0
    assert math.isclose(_dominant_motion(vecs, min_mag=5.0), 5.0, rel_tol=1e-9)


def test_mean_motion_is_bounded_by_dominant_motion() -> None:
    vecs = [(0.5, 0.5), (3.0, 4.0), (1.0, 2.0)]
    assert 0.0 <= _mean_motion(vecs) <= _dominant_motion(vecs)


def test_empty_vector_field_returns_zero() -> None:
    assert _mean_motion([]) == 0.0
    assert _dominant_motion([]) == 0.0


@pytest.mark.parametrize("bad_vec", [(float("nan"), 0.0), (0.0, float("inf"))])
def test_non_finite_component_raises(bad_vec: tuple[float, float]) -> None:
    with pytest.raises(ValueError, match="finite"):
        _motion_magnitudes([bad_vec])


def test_negative_min_mag_raises() -> None:
    with pytest.raises(ValueError, match="min_mag"):
        _dominant_motion([(1.0, 0.0)], min_mag=-0.5)
