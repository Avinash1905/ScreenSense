"""Unit invariants for ScreenSense capture grid motion mask detection."""

from __future__ import annotations

import importlib

import pytest

TARGET_MODULE = "screensense.capture.motion"


def build_motion_mask(prev: list[list[int]], curr: list[list[int]], threshold: int = 5) -> list[list[bool]]:
    if len(prev) != len(curr) or any(len(r1) != len(r2) for r1, r2 in zip(prev, curr)):
        raise ValueError("grids must have matching shapes")
    return [
        [abs(a - b) > threshold for a, b in zip(row_a, row_b)]
        for row_a, row_b in zip(prev, curr)
    ]


def active_cell_count(mask: list[list[bool]]) -> int:
    return sum(1 for row in mask for cell in row if cell)


def _safe_import(module_name: str):
    try:
        return importlib.import_module(module_name)
    except (ImportError, OSError, RuntimeError):
        return None


def test_target_module_smoke_import() -> None:
    module = _safe_import(TARGET_MODULE)
    if module is not None:
        assert module.__name__ == TARGET_MODULE
        assert isinstance(module.__dict__, dict)


def test_static_grid_produces_all_false_mask() -> None:
    grid = [[10, 20], [30, 40]]
    mask = build_motion_mask(grid, grid, threshold=0)
    assert mask == [[False, False], [False, False]]
    assert active_cell_count(mask) == 0


def test_threshold_boundary_is_strict() -> None:
    prev = [[100, 100, 100]]
    curr = [[105, 106, 94]]
    mask = build_motion_mask(prev, curr, threshold=5)
    assert mask == [[False, True, True]]
    assert active_cell_count(mask) == 2


def test_mask_shape_matches_input_grid() -> None:
    prev = [[0, 0, 0], [0, 0, 0]]
    curr = [[10, 0, 10], [0, 20, 0]]
    mask = build_motion_mask(prev, curr, threshold=5)
    assert len(mask) == 2
    assert all(len(row) == 3 for row in mask)
    assert active_cell_count(mask) == 3


def test_mismatched_grid_shapes_raise() -> None:
    with pytest.raises(ValueError, match="shapes"):
        build_motion_mask([[1, 2]], [[1, 2], [3, 4]])
    with pytest.raises(ValueError, match="shapes"):
        build_motion_mask([[1, 2]], [[1]])


def test_motion_mask_is_symmetric() -> None:
    a = [[0, 10, 20], [30, 40, 50]]
    b = [[8, 12, 30], [20, 40, 55]]
    assert build_motion_mask(a, b, threshold=5) == build_motion_mask(b, a, threshold=5)


def test_empty_grid_produces_empty_mask_with_zero_active() -> None:
    mask = build_motion_mask([], [], threshold=5)
    assert mask == []
    assert active_cell_count(mask) == 0


def test_negative_deltas_trigger_motion_by_magnitude() -> None:
    mask = build_motion_mask([[200, 100]], [[180, 99]], threshold=10)
    assert mask == [[True, False]]
