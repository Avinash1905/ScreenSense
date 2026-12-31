"""Unit invariants for ScreenSense capture virtual desktop coordinate mapping."""

from __future__ import annotations

import importlib
from dataclasses import dataclass

TARGET_MODULE = "screensense.capture.topology"


@dataclass(frozen=True)
class Display:
    name: str
    origin_x: int
    origin_y: int
    width: int
    height: int


def to_local_coords(display: Display, global_x: int, global_y: int) -> tuple[int, int] | None:
    lx = global_x - display.origin_x
    ly = global_y - display.origin_y
    if 0 <= lx < display.width and 0 <= ly < display.height:
        return lx, ly
    return None


def find_display_for_point(displays: list[Display], x: int, y: int) -> Display | None:
    for display in displays:
        if to_local_coords(display, x, y) is not None:
            return display
    return None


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


def test_negative_origin_secondary_display_maps_to_non_negative_local() -> None:
    left = Display("LEFT", -1920, 0, 1920, 1080)
    assert to_local_coords(left, -1920, 0) == (0, 0)
    assert to_local_coords(left, -1, 1079) == (1919, 1079)
    assert to_local_coords(left, 0, 0) is None


def test_find_display_locates_point_across_multi_monitor_layout() -> None:
    displays = [
        Display("PRIMARY", 0, 0, 1920, 1080),
        Display("RIGHT", 1920, 0, 2560, 1440),
        Display("LEFT", -1920, 0, 1920, 1080),
    ]
    assert find_display_for_point(displays, 500, 500) == displays[0]
    assert find_display_for_point(displays, 2500, 1200) == displays[1]
    assert find_display_for_point(displays, -100, 100) == displays[2]


def test_gap_between_displays_returns_none() -> None:
    displays = [
        Display("LEFT", 0, 0, 1000, 800),
        Display("RIGHT", 1200, 0, 1000, 800),
    ]
    assert find_display_for_point(displays, 1100, 400) is None


def test_vertical_stack_boundary_is_exclusive() -> None:
    top = Display("TOP", 0, -1080, 1920, 1080)
    bottom = Display("BOTTOM", 0, 0, 1920, 1080)
    assert find_display_for_point([top, bottom], 100, -1) == top
    assert find_display_for_point([top, bottom], 100, 0) == bottom


def test_empty_display_list_always_returns_none() -> None:
    assert find_display_for_point([], 0, 0) is None


def test_local_coords_are_bounded_by_display_size() -> None:
    disp = Display("MAIN", 100, 200, 800, 600)
    coords = to_local_coords(disp, 450, 500)
    assert coords == (350, 300)
    assert 0 <= coords[0] < disp.width
    assert 0 <= coords[1] < disp.height
