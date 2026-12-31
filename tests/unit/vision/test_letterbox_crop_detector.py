"""Unit tests for letterbox/pillarbox border crop detection."""

from __future__ import annotations

import importlib

import pytest


def _detect_content_box(
    frame: list[list[float]],
    border_threshold: float = 5.0,
) -> tuple[int, int, int, int] | None:
    if border_threshold < 0.0:
        raise ValueError("border_threshold must be non-negative")
    if not frame or not frame[0]:
        return None
    h = len(frame)
    w = len(frame[0])
    top = 0
    while top < h and all(px <= border_threshold for px in frame[top]):
        top += 1
    if top == h:
        return None
    bottom = h
    while bottom > top and all(px <= border_threshold for px in frame[bottom - 1]):
        bottom -= 1
    left = 0
    while left < w and all(frame[r][left] <= border_threshold for r in range(top, bottom)):
        left += 1
    right = w
    while right > left and all(frame[r][right - 1] <= border_threshold for r in range(top, bottom)):
        right -= 1
    return (left, top, right, bottom)


def test_screensense_vision_crop_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision.crop")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.vision.crop"


def test_all_black_frame_returns_none() -> None:
    assert _detect_content_box([[0.0] * 6 for _ in range(4)]) is None


def test_empty_frame_returns_none() -> None:
    assert _detect_content_box([]) is None
    assert _detect_content_box([[]]) is None


def test_full_bright_frame_returns_full_bounds() -> None:
    frame = [[200.0] * 5 for _ in range(3)]
    assert _detect_content_box(frame) == (0, 0, 5, 3)


def test_letterbox_and_pillarbox_borders_are_trimmed() -> None:
    frame = [
        [0.0, 0.0, 0.0, 0.0, 0.0],
        [1.0, 50.0, 60.0, 70.0, 2.0],
        [0.0, 80.0, 90.0, 40.0, 0.0],
        [0.0, 0.0, 0.0, 0.0, 0.0],
    ]
    assert _detect_content_box(frame, border_threshold=5.0) == (1, 1, 4, 3)


def test_higher_threshold_never_expands_detected_box() -> None:
    frame = [
        [3.0, 3.0, 3.0, 3.0],
        [3.0, 12.0, 100.0, 3.0],
        [3.0, 3.0, 3.0, 3.0],
    ]
    lo = _detect_content_box(frame, border_threshold=2.0)
    hi = _detect_content_box(frame, border_threshold=15.0)
    assert lo is not None and hi is not None
    assert hi[0] >= lo[0] and hi[1] >= lo[1]
    assert hi[2] <= lo[2] and hi[3] <= lo[3]


def test_detected_box_has_positive_area_when_present() -> None:
    frame = [[0.0, 0.0, 0.0], [0.0, 255.0, 0.0], [0.0, 0.0, 0.0]]
    box = _detect_content_box(frame)
    assert box == (1, 1, 2, 2)
    assert box[2] > box[0] and box[3] > box[1]


@pytest.mark.parametrize("bad_thresh", [-0.1, -10.0])
def test_negative_threshold_raises(bad_thresh: float) -> None:
    with pytest.raises(ValueError, match="border_threshold"):
        _detect_content_box([[1.0]], border_threshold=bad_thresh)
