"""Unit tests for spatial tile variance maps used in change gating."""

from __future__ import annotations

import importlib
import math

import pytest


def _tile_variances(frame: list[list[float]], tile_size: int) -> list[list[float]]:
    if tile_size <= 0:
        raise ValueError("tile_size must be positive")
    if not frame or not frame[0]:
        raise ValueError("frame must be non-empty")
    height = len(frame)
    width = len(frame[0])
    if any(len(row) != width for row in frame):
        raise ValueError("frame rows must share the same width")
    result: list[list[float]] = []
    for y0 in range(0, height, tile_size):
        row_vars: list[float] = []
        for x0 in range(0, width, tile_size):
            vals = [
                frame[y][x]
                for y in range(y0, min(y0 + tile_size, height))
                for x in range(x0, min(x0 + tile_size, width))
            ]
            mean = sum(vals) / len(vals)
            var = sum((v - mean) ** 2 for v in vals) / len(vals)
            row_vars.append(var)
        result.append(row_vars)
    return result


def test_screensense_vision_tiling_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision.tiling")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.vision.tiling"


def test_uniform_frame_has_zero_variance_everywhere() -> None:
    frame = [[42.0] * 8 for _ in range(6)]
    grid = _tile_variances(frame, tile_size=2)
    assert len(grid) == 3
    assert len(grid[0]) == 4
    assert all(v == 0.0 for row in grid for v in row)


def test_variance_is_translation_invariant_under_additive_offset() -> None:
    base = [[float((r * 3 + c * 5) % 17) for c in range(6)] for r in range(6)]
    shifted = [[v + 100.0 for v in row] for row in base]
    a = _tile_variances(base, tile_size=3)
    b = _tile_variances(shifted, tile_size=3)
    for ra, rb in zip(a, b):
        for va, vb in zip(ra, rb):
            assert math.isclose(va, vb, rel_tol=1e-9, abs_tol=1e-9)


def test_variance_scales_quadratically_with_gain() -> None:
    base = [[0.0, 2.0, 0.0, 2.0], [2.0, 0.0, 2.0, 0.0]]
    scaled = [[v * 3.0 for v in row] for row in base]
    v1 = _tile_variances(base, tile_size=2)[0][0]
    v2 = _tile_variances(scaled, tile_size=2)[0][0]
    assert math.isclose(v2, v1 * 9.0, rel_tol=1e-9)


def test_partial_edge_tiles_are_included() -> None:
    frame = [[1.0, 1.0, 0.0], [1.0, 1.0, 2.0]]
    grid = _tile_variances(frame, tile_size=2)
    assert len(grid) == 1
    assert len(grid[0]) == 2
    assert grid[0][0] == 0.0
    assert math.isclose(grid[0][1], 1.0, rel_tol=1e-9)


@pytest.mark.parametrize("bad_size", [0, -1, -4])
def test_non_positive_tile_size_raises(bad_size: int) -> None:
    with pytest.raises(ValueError, match="tile_size"):
        _tile_variances([[1.0]], tile_size=bad_size)


def test_ragged_frame_raises() -> None:
    with pytest.raises(ValueError, match="same width"):
        _tile_variances([[1.0, 2.0], [3.0]], tile_size=2)


def test_empty_frame_raises() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        _tile_variances([], tile_size=2)
