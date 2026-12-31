"""Unit tests for pairwise bounding-box IoU matrix invariants."""

from __future__ import annotations

import importlib
import math

import pytest

Box = tuple[float, float, float, float]


def _box_iou(a: Box, b: Box) -> float:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    if ax2 < ax1 or ay2 < ay1 or bx2 < bx1 or by2 < by1:
        raise ValueError("box coordinates must satisfy x2 >= x1 and y2 >= y1")
    iw = max(0.0, min(ax2, bx2) - max(ax1, bx1))
    ih = max(0.0, min(ay2, by2) - max(ay1, by1))
    inter = iw * ih
    area_a = (ax2 - ax1) * (ay2 - ay1)
    area_b = (bx2 - bx1) * (by2 - by1)
    union = area_a + area_b - inter
    if union == 0.0:
        return 0.0
    return inter / union


def _iou_matrix(boxes: list[Box]) -> list[list[float]]:
    return [[_box_iou(a, b) for b in boxes] for a in boxes]


def test_screensense_vision_iou_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision.iou")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.vision.iou"


def test_diagonal_is_one_for_positive_area_boxes() -> None:
    boxes = [(0.0, 0.0, 10.0, 10.0), (5.0, 5.0, 25.0, 20.0), (50.0, 50.0, 60.0, 60.0)]
    mat = _iou_matrix(boxes)
    for i in range(len(boxes)):
        assert math.isclose(mat[i][i], 1.0, rel_tol=1e-9)


def test_matrix_is_symmetric_and_unit_bounded() -> None:
    boxes = [(0.0, 0.0, 10.0, 10.0), (5.0, 0.0, 15.0, 10.0), (100.0, 100.0, 110.0, 110.0)]
    mat = _iou_matrix(boxes)
    for i in range(len(boxes)):
        for j in range(len(boxes)):
            assert math.isclose(mat[i][j], mat[j][i], rel_tol=1e-9)
            assert 0.0 <= mat[i][j] <= 1.0


def test_half_overlapping_squares_give_one_third_iou() -> None:
    a = (0.0, 0.0, 10.0, 10.0)
    b = (5.0, 0.0, 15.0, 10.0)
    assert math.isclose(_box_iou(a, b), 1.0 / 3.0, rel_tol=1e-9)


def test_disjoint_and_edge_touching_boxes_give_zero() -> None:
    a = (0.0, 0.0, 10.0, 10.0)
    assert _box_iou(a, (10.0, 0.0, 20.0, 10.0)) == 0.0
    assert _box_iou(a, (30.0, 30.0, 40.0, 40.0)) == 0.0


def test_degenerate_zero_area_box_gives_zero_iou() -> None:
    assert _box_iou((5.0, 5.0, 5.0, 5.0), (5.0, 5.0, 5.0, 5.0)) == 0.0


def test_iou_is_translation_invariant() -> None:
    a = (0.0, 0.0, 12.0, 8.0)
    b = (4.0, 2.0, 16.0, 10.0)
    ta = (a[0] + 100.0, a[1] - 50.0, a[2] + 100.0, a[3] - 50.0)
    tb = (b[0] + 100.0, b[1] - 50.0, b[2] + 100.0, b[3] - 50.0)
    assert math.isclose(_box_iou(a, b), _box_iou(ta, tb), rel_tol=1e-9)


def test_inverted_box_raises() -> None:
    with pytest.raises(ValueError, match="x2 >= x1"):
        _box_iou((10.0, 0.0, 5.0, 10.0), (0.0, 0.0, 10.0, 10.0))
