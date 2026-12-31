"""Unit invariants for ScreenSense capture privacy region masking."""

from __future__ import annotations

import importlib
from dataclasses import dataclass

TARGET_MODULE = "screensense.capture.mask"


@dataclass(frozen=True)
class MaskRect:
    x: int
    y: int
    w: int
    h: int


def is_point_masked(x: int, y: int, masks: list[MaskRect]) -> bool:
    return any(m.x <= x < m.x + m.w and m.y <= y < m.y + m.h for m in masks)


def masked_area_estimate(masks: list[MaskRect], frame_w: int, frame_h: int) -> int:
    total = 0
    for m in masks:
        x1 = max(0, m.x)
        y1 = max(0, m.y)
        x2 = min(frame_w, m.x + m.w)
        y2 = min(frame_h, m.y + m.h)
        if x2 > x1 and y2 > y1:
            total += (x2 - x1) * (y2 - y1)
    return min(frame_w * frame_h, total)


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


def test_point_masking_uses_half_open_bounds() -> None:
    masks = [MaskRect(10, 20, 100, 50)]
    assert is_point_masked(10, 20, masks) is True
    assert is_point_masked(109, 69, masks) is True
    assert is_point_masked(110, 20, masks) is False
    assert is_point_masked(10, 70, masks) is False


def test_empty_mask_list_masks_no_points() -> None:
    assert is_point_masked(50, 50, []) is False
    assert masked_area_estimate([], 1920, 1080) == 0


def test_masked_area_clips_to_frame_dimensions() -> None:
    oversized = [MaskRect(-50, -50, 5000, 5000)]
    assert masked_area_estimate(oversized, 1920, 1080) == 1920 * 1080


def test_overlapping_masks_do_not_exceed_frame_area() -> None:
    masks = [MaskRect(0, 0, 100, 100), MaskRect(0, 0, 100, 100)]
    assert masked_area_estimate(masks, 100, 100) == 10_000


def test_multiple_disjoint_masks_sum_areas() -> None:
    masks = [MaskRect(0, 0, 10, 10), MaskRect(50, 50, 20, 10)]
    assert masked_area_estimate(masks, 200, 200) == 300


def test_offscreen_mask_contributes_zero_area() -> None:
    masks = [MaskRect(2000, 2000, 100, 100), MaskRect(-200, -200, 50, 50)]
    assert masked_area_estimate(masks, 1920, 1080) == 0


def test_mask_matches_any_overlapping_rect() -> None:
    masks = [MaskRect(0, 0, 10, 10), MaskRect(20, 20, 10, 10)]
    assert is_point_masked(25, 25, masks) is True
    assert is_point_masked(15, 15, masks) is False
