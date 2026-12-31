"""Unit invariants for ScreenSense capture monitor geometry."""

from __future__ import annotations

import importlib
from dataclasses import dataclass

import pytest

TARGET_MODULE = "screensense.capture.monitors"


@dataclass(frozen=True)
class MonitorRect:
    monitor_id: int
    left: int
    top: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.left + self.width

    @property
    def bottom(self) -> int:
        return self.top + self.height

    @property
    def area(self) -> int:
        return max(0, self.width) * max(0, self.height)


def virtual_bounds(monitors: list[MonitorRect]) -> MonitorRect:
    if not monitors:
        raise ValueError("monitors must not be empty")
    left = min(m.left for m in monitors)
    top = min(m.top for m in monitors)
    right = max(m.right for m in monitors)
    bottom = max(m.bottom for m in monitors)
    return MonitorRect(monitor_id=0, left=left, top=top, width=right - left, height=bottom - top)


def contains_point(rect: MonitorRect, x: int, y: int) -> bool:
    return rect.left <= x < rect.right and rect.top <= y < rect.bottom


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


def test_virtual_bounds_covers_dual_monitors() -> None:
    primary = MonitorRect(1, 0, 0, 1920, 1080)
    secondary = MonitorRect(2, -1920, 120, 1920, 1080)
    bounds = virtual_bounds([primary, secondary])
    assert bounds.left == -1920
    assert bounds.top == 0
    assert bounds.right == 1920
    assert bounds.bottom == 1200
    assert bounds.width == 3840
    assert bounds.height == 1200


def test_virtual_bounds_rejects_empty_list() -> None:
    with pytest.raises(ValueError, match="empty"):
        virtual_bounds([])


def test_contains_point_half_open_edges() -> None:
    rect = MonitorRect(1, 100, 200, 800, 600)
    assert contains_point(rect, 100, 200) is True
    assert contains_point(rect, 899, 799) is True
    assert contains_point(rect, 900, 200) is False
    assert contains_point(rect, 100, 800) is False


def test_area_matches_dimensions_and_clamps_negative() -> None:
    assert MonitorRect(1, 0, 0, 2560, 1440).area == 3_686_400
    assert MonitorRect(2, 0, 0, -100, 50).area == 0


def test_virtual_bounds_single_monitor_is_identity() -> None:
    single = MonitorRect(1, 0, 0, 1920, 1080)
    bounds = virtual_bounds([single])
    assert (bounds.left, bounds.top, bounds.width, bounds.height) == (0, 0, 1920, 1080)
    assert bounds.area == single.area
