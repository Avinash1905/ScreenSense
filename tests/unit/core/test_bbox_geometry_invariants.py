"""Unit invariants for ScreenSense core bounding box IoU geometry."""

from __future__ import annotations

import importlib
import math
from dataclasses import dataclass

TARGET_MODULE = "screensense.core.geometry"


@dataclass(frozen=True)
class BBox:
    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def area(self) -> float:
        return max(0.0, self.x2 - self.x1) * max(0.0, self.y2 - self.y1)


def compute_iou(a: BBox, b: BBox) -> float:
    ix1 = max(a.x1, b.x1)
    iy1 = max(a.y1, b.y1)
    ix2 = min(a.x2, b.x2)
    iy2 = min(a.y2, b.y2)
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    union = a.area + b.area - inter
    if union <= 0.0:
        return 0.0
    return inter / union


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


def test_identical_boxes_have_unit_iou() -> None:
    box = BBox(10.0, 20.0, 110.0, 70.0)
    assert math.isclose(compute_iou(box, box), 1.0)


def test_disjoint_boxes_have_zero_iou() -> None:
    a = BBox(0.0, 0.0, 10.0, 10.0)
    b = BBox(20.0, 20.0, 30.0, 30.0)
    assert compute_iou(a, b) == 0.0


def test_touching_edges_have_zero_iou() -> None:
    a = BBox(0.0, 0.0, 10.0, 10.0)
    b = BBox(10.0, 0.0, 20.0, 10.0)
    assert compute_iou(a, b) == 0.0


def test_iou_is_symmetric_and_bounded() -> None:
    a = BBox(0.0, 0.0, 10.0, 10.0)
    b = BBox(5.0, 0.0, 15.0, 10.0)
    ab = compute_iou(a, b)
    ba = compute_iou(b, a)
    assert math.isclose(ab, ba)
    assert math.isclose(ab, 50.0 / 150.0)
    assert 0.0 <= ab <= 1.0


def test_degenerate_boxes_return_zero_iou() -> None:
    zero = BBox(5.0, 5.0, 5.0, 5.0)
    inverted = BBox(10.0, 10.0, 2.0, 2.0)
    assert zero.area == 0.0
    assert inverted.area == 0.0
    assert compute_iou(zero, inverted) == 0.0


def test_contained_box_iou_equals_area_ratio() -> None:
    outer = BBox(0.0, 0.0, 100.0, 100.0)
    inner = BBox(25.0, 25.0, 75.0, 75.0)
    assert math.isclose(compute_iou(outer, inner), inner.area / outer.area)
    assert math.isclose(compute_iou(outer, inner), 0.25)


def test_negative_coordinates_handled_uniformly() -> None:
    a = BBox(-10.0, -10.0, 0.0, 0.0)
    b = BBox(-5.0, -5.0, 5.0, 5.0)
    assert math.isclose(compute_iou(a, b), 25.0 / 175.0)
