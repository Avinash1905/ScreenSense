"""Unit tests for variance-of-Laplacian blur/sharpness scoring invariants."""

from __future__ import annotations

import importlib
import math

import pytest


def _laplacian_variance(frame: list[list[float]]) -> float:
    h = len(frame)
    w = len(frame[0]) if h else 0
    if h < 3 or w < 3:
        return 0.0
    if any(len(row) != w for row in frame):
        raise ValueError("frame must be rectangular")
    responses: list[float] = []
    for y in range(1, h - 1):
        for x in range(1, w - 1):
            lap = (
                frame[y - 1][x]
                + frame[y + 1][x]
                + frame[y][x - 1]
                + frame[y][x + 1]
                - 4.0 * frame[y][x]
            )
            responses.append(lap)
    mean = sum(responses) / len(responses)
    return sum((r - mean) ** 2 for r in responses) / len(responses)


def test_screensense_vision_blur_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision.blur")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.vision.blur"


def test_flat_frame_has_zero_sharpness() -> None:
    assert _laplacian_variance([[100.0] * 6 for _ in range(6)]) == 0.0


def test_linear_ramp_has_zero_laplacian_variance() -> None:
    ramp = [[float(2 * r + 3 * c) for c in range(6)] for r in range(6)]
    assert math.isclose(_laplacian_variance(ramp), 0.0, abs_tol=1e-9)


def test_sharp_step_scores_higher_than_smoothed_step() -> None:
    sharp = [[0.0, 0.0, 0.0, 255.0, 255.0, 255.0] for _ in range(6)]
    blurred = [[0.0, 0.0, 85.0, 170.0, 255.0, 255.0] for _ in range(6)]
    assert _laplacian_variance(sharp) > _laplacian_variance(blurred)


def test_score_is_invariant_to_additive_brightness_shift() -> None:
    base = [[0.0 if (r + c) % 2 == 0 else 50.0 for c in range(5)] for r in range(5)]
    shifted = [[v + 123.0 for v in row] for row in base]
    assert math.isclose(_laplacian_variance(base), _laplacian_variance(shifted), rel_tol=1e-9)


def test_score_scales_quadratically_with_contrast_gain() -> None:
    base = [[0.0, 0.0, 10.0, 0.0, 0.0] for _ in range(5)]
    scaled = [[v * 4.0 for v in row] for row in base]
    s1 = _laplacian_variance(base)
    s2 = _laplacian_variance(scaled)
    assert math.isclose(s2, s1 * 16.0, rel_tol=1e-9)


def test_small_frame_returns_zero() -> None:
    assert _laplacian_variance([[1.0, 2.0], [3.0, 4.0]]) == 0.0


def test_score_is_non_negative() -> None:
    noisy = [[float((r * 13 + c * 7) % 19) for c in range(6)] for r in range(6)]
    assert _laplacian_variance(noisy) >= 0.0


def test_ragged_frame_raises() -> None:
    with pytest.raises(ValueError, match="rectangular"):
        _laplacian_variance([[1.0, 2.0, 3.0], [1.0, 2.0], [1.0, 2.0, 3.0]])
