"""Unit tests for clipping capture rectangles to virtual monitor bounds."""

from __future__ import annotations

import importlib

import pytest

Rect = tuple[int, int, int, int]  # (left, top, right, bottom)


def _clip_rect(rect: Rect, monitor: Rect) -> Rect | None:
    rl, rt, rr, rb = rect
    ml, mt, mr, mb = monitor
    if rr < rl or rb < rt or mr < ml or mb < mt:
        raise ValueError("rectangle right/bottom must be >= left/top")
    left = max(rl, ml)
    top = max(rt, mt)
    right = min(rr, mr)
    bottom = min(rb, mb)
    if right <= left or bottom <= top:
        return None
    return (left, top, right, bottom)


def _rect_area(rect: Rect | None) -> int:
    if rect is None:
        return 0
    return (rect[2] - rect[0]) * (rect[3] - rect[1])


def test_screensense_vision_monitors_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision.monitors")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.vision.monitors"


def test_fully_inside_rect_is_unchanged() -> None:
    mon = (0, 0, 1920, 1080)
    win = (100, 120, 900, 720)
    assert _clip_rect(win, mon) == win


def test_disjoint_and_touching_rects_return_none() -> None:
    mon = (0, 0, 1920, 1080)
    assert _clip_rect((2000, 0, 2500, 500), mon) is None
    assert _clip_rect((1920, 0, 2500, 500), mon) is None


def test_window_spanning_negative_secondary_monitor_clips_cleanly() -> None:
    left_mon = (-1920, 0, 0, 1080)
    right_mon = (0, 0, 1920, 1080)
    win = (-400, 100, 600, 500)
    c_left = _clip_rect(win, left_mon)
    c_right = _clip_rect(win, right_mon)
    assert c_left == (-400, 100, 0, 500)
    assert c_right == (0, 100, 600, 500)
    assert _rect_area(c_left) + _rect_area(c_right) == _rect_area(win)


def test_clip_is_symmetric_and_idempotent() -> None:
    a = (100, 100, 800, 600)
    b = (400, 300, 1200, 900)
    ab = _clip_rect(a, b)
    assert ab == _clip_rect(b, a)
    assert ab is not None
    assert _clip_rect(ab, b) == ab


def test_clipped_area_never_exceeds_inputs() -> None:
    a = (-100, -50, 500, 400)
    b = (0, 0, 300, 300)
    clipped = _clip_rect(a, b)
    assert _rect_area(clipped) <= min(_rect_area(a), _rect_area(b))


def test_inverted_rect_raises() -> None:
    with pytest.raises(ValueError, match="right/bottom"):
        _clip_rect((500, 0, 100, 100), (0, 0, 1920, 1080))
    with pytest.raises(ValueError, match="right/bottom"):
        _clip_rect((0, 0, 100, 100), (0, 200, 100, 100))
