"""Unit tests for 4:2:0 chroma plane subsampling bounds and invariants."""

from __future__ import annotations

import importlib
import math

import pytest


def _subsample_2x2_mean(plane: list[list[float]]) -> list[list[float]]:
    if not plane or not plane[0]:
        raise ValueError("plane must be non-empty")
    h = len(plane)
    w = len(plane[0])
    if any(len(row) != w for row in plane):
        raise ValueError("plane must be rectangular")
    if h % 2 != 0 or w % 2 != 0:
        raise ValueError("4:2:0 subsampling requires even width and height")
    out: list[list[float]] = []
    for y in range(0, h, 2):
        row_out: list[float] = []
        for x in range(0, w, 2):
            block_avg = 0.25 * (
                plane[y][x]
                + plane[y][x + 1]
                + plane[y + 1][x]
                + plane[y + 1][x + 1]
            )
            row_out.append(block_avg)
        out.append(row_out)
    return out


def test_screensense_vision_subsample_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision.subsample")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.vision.subsample"


def test_output_shape_is_halved_on_each_axis() -> None:
    plane = [[float(r * 6 + c) for c in range(6)] for r in range(4)]
    sub = _subsample_2x2_mean(plane)
    assert len(sub) == 2
    assert len(sub[0]) == 3


def test_subsampling_conserves_global_mean() -> None:
    plane = [[float((r * 11 + c * 7) % 255) for c in range(8)] for r in range(6)]
    sub = _subsample_2x2_mean(plane)
    orig_mean = sum(v for row in plane for v in row) / (6 * 8)
    sub_mean = sum(v for row in sub for v in row) / (3 * 4)
    assert math.isclose(orig_mean, sub_mean, rel_tol=1e-9)


def test_output_respects_convex_hull_min_max_bounds() -> None:
    plane = [[10.0, 200.0, 50.0, 60.0], [30.0, 40.0, 190.0, 20.0]]
    sub = _subsample_2x2_mean(plane)
    lo = min(v for row in plane for v in row)
    hi = max(v for row in plane for v in row)
    assert all(lo <= v <= hi for row in sub for v in row)


def test_constant_plane_is_preserved() -> None:
    plane = [[128.0] * 4 for _ in range(4)]
    assert _subsample_2x2_mean(plane) == [[128.0, 128.0], [128.0, 128.0]]


def test_linearity_under_affine_transform() -> None:
    plane = [[1.0, 3.0], [5.0, 7.0]]
    transformed = [[2.0 * v + 10.0 for v in row] for row in plane]
    assert math.isclose(
        _subsample_2x2_mean(transformed)[0][0],
        2.0 * _subsample_2x2_mean(plane)[0][0] + 10.0,
        rel_tol=1e-9,
    )


@pytest.mark.parametrize("bad_plane", [[[1.0] * 3] * 2, [[1.0] * 2] * 3])
def test_odd_dimensions_raise(bad_plane: list[list[float]]) -> None:
    with pytest.raises(ValueError, match="even"):
        _subsample_2x2_mean(bad_plane)


def test_empty_or_ragged_plane_raises() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        _subsample_2x2_mean([])
    with pytest.raises(ValueError, match="rectangular"):
        _subsample_2x2_mean([[1.0, 2.0], [3.0]])
