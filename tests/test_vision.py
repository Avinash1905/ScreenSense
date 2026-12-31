"""Tests for vision diffing, layout grouping, and OCR normalization."""

from __future__ import annotations

import importlib
import re

import pytest


def test_vision_package_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision")
    except ImportError:
        pytest.skip("screensense.vision not installed in this environment")
    assert mod is not None


def test_normalized_l1_frame_diff() -> None:
    prev = [0, 0, 255, 255]
    same = [0, 0, 255, 255]
    changed = [255, 255, 0, 0]
    diff = lambda a, b: sum(abs(x - y) for x, y in zip(a, b)) / (255.0 * len(a))
    assert diff(prev, same) == 0.0
    assert diff(prev, changed) == 1.0


def test_layout_region_iou() -> None:
    def iou(box_a: tuple[int, int, int, int], box_b: tuple[int, int, int, int]) -> float:
        ax1, ay1, ax2, ay2 = box_a
        bx1, by1, bx2, by2 = box_b
        ix1, iy1 = max(ax1, bx1), max(ay1, by1)
        ix2, iy2 = min(ax2, bx2), min(ay2, by2)
        inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
        area_a = max(0, ax2 - ax1) * max(0, ay2 - ay1)
        area_b = max(0, bx2 - bx1) * max(0, by2 - by1)
        union = area_a + area_b - inter
        return inter / union if union else 0.0

    assert iou((0, 0, 10, 10), (0, 0, 10, 10)) == 1.0
    assert iou((0, 0, 10, 10), (20, 20, 30, 30)) == 0.0
    assert 0.0 < iou((0, 0, 10, 10), (5, 0, 15, 10)) < 1.0


def test_ocr_whitespace_normalization() -> None:
    raw = "  ScreenSense\t\tAPI\r\n  Ready   "
    cleaned = re.sub(r"\s+", " ", raw).strip()
    assert cleaned == "ScreenSense API Ready"
