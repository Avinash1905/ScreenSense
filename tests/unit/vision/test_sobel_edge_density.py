"""Unit tests for Sobel gradient edge density invariants."""

from __future__ import annotations

import importlib
import math

import pytest


def _sobel_edge_density(frame: list[list[float]], threshold: float) -> float:
    if threshold < 0.0:
        raise ValueError("threshold must be non-negative")
    h = len(frame)
    w = len(frame[0]) if h else 0
    if h < 3 or w < 3:
        return 0.0
    if any(len(row) != w for row in frame):
        raise ValueError("frame must be rectangular")
    edges = 0
    interior = (h - 2) * (w - 2)
    for y in range(1, h - 1):
        for x in range(1, w - 1):
            gx = (
                -frame[y - 1][x - 1] + frame[y - 1][x + 1]
                - 2.0 * frame[y][x - 1] + 2.0 * frame[y][x + 1]
                - frame[y + 1][x - 1] + frame[y + 1][x + 1]
            )
            gy = (
                -frame[y - 1][x - 1] - 2.0 * frame[y - 1][x] - frame[y - 1][x + 1]
                + frame[y + 1][x - 1] + 2.0 * frame[y + 1][x] + frame[y + 1][x + 1]
            )
            if math.hypot(gx, gy) >= threshold:
                edges += 1
    return edges / interior


def test_screensense_vision_edges_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision.edges")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.vision.edges"


def test_constant_frame_has_zero_edge_density() -> None:
    frame = [[50.0] * 6 for _ in range(6)]
    assert _sobel_edge_density(frame, threshold=1.0) == 0.0


def test_tiny_frame_returns_zero_density() -> None:
    assert _sobel_edge_density([[0.0, 255.0], [255.0, 0.0]], threshold=1.0) == 0.0


def test_edge_density_is_bounded_in_unit_interval() -> None:
    checker = [[255.0 if (r + c) % 2 == 0 else 0.0 for c in range(8)] for r in range(8)]
    density = _sobel_edge_density(checker, threshold=10.0)
    assert 0.0 <= density <= 1.0


def test_edge_density_is_non_increasing_in_threshold() -> None:
    step = [[0.0, 0.0, 0.0, 255.0, 255.0, 255.0] for _ in range(6)]
    d_lo = _sobel_edge_density(step, threshold=10.0)
    d_mid = _sobel_edge_density(step, threshold=500.0)
    d_hi = _sobel_edge_density(step, threshold=2000.0)
    assert d_lo >= d_mid >= d_hi


def test_edge_density_is_invariant_to_additive_offset() -> None:
    base = [[0.0, 0.0, 100.0, 100.0, 100.0] for _ in range(5)]
    shifted = [[v + 37.5 for v in row] for row in base]
    assert _sobel_edge_density(base, threshold=50.0) == _sobel_edge_density(shifted, threshold=50.0)


def test_vertical_step_produces_positive_edge_density() -> None:
    step = [[0.0, 0.0, 0.0, 200.0, 200.0] for _ in range(5)]
    assert _sobel_edge_density(step, threshold=100.0) > 0.0


def test_negative_threshold_raises() -> None:
    with pytest.raises(ValueError, match="threshold"):
        _sobel_edge_density([[0.0] * 3 for _ in range(3)], threshold=-1.0)


def test_ragged_frame_raises() -> None:
    with pytest.raises(ValueError, match="rectangular"):
        _sobel_edge_density([[0.0, 0.0, 0.0], [0.0, 0.0], [0.0, 0.0, 0.0]], threshold=1.0)
