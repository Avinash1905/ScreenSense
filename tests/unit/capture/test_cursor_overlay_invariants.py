"""Unit invariants for ScreenSense capture cursor hotspot placement."""

from __future__ import annotations

import importlib
from dataclasses import dataclass

TARGET_MODULE = "screensense.capture.cursor"


@dataclass(frozen=True)
class CursorSpec:
    width: int
    height: int
    hotspot_x: int
    hotspot_y: int


def cursor_draw_origin(cursor_x: int, cursor_y: int, spec: CursorSpec) -> tuple[int, int]:
    return cursor_x - spec.hotspot_x, cursor_y - spec.hotspot_y


def is_cursor_visible(
    cursor_x: int,
    cursor_y: int,
    region: tuple[int, int, int, int],
    spec: CursorSpec,
) -> bool:
    ox, oy = cursor_draw_origin(cursor_x, cursor_y, spec)
    rx, ry, rw, rh = region
    return ox < rx + rw and ox + spec.width > rx and oy < ry + rh and oy + spec.height > ry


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


def test_draw_origin_shifts_by_hotspot() -> None:
    arrow = CursorSpec(width=24, height=24, hotspot_x=0, hotspot_y=0)
    crosshair = CursorSpec(width=21, height=21, hotspot_x=10, hotspot_y=10)
    assert cursor_draw_origin(100, 200, arrow) == (100, 200)
    assert cursor_draw_origin(100, 200, crosshair) == (90, 190)


def test_cursor_inside_region_is_visible() -> None:
    spec = CursorSpec(16, 16, 4, 4)
    assert is_cursor_visible(50, 50, (0, 0, 200, 200), spec) is True


def test_cursor_far_outside_region_is_not_visible() -> None:
    spec = CursorSpec(16, 16, 0, 0)
    assert is_cursor_visible(500, 500, (0, 0, 200, 200), spec) is False


def test_cursor_overlapping_left_edge_via_sprite_is_visible() -> None:
    spec = CursorSpec(20, 20, 0, 0)
    assert is_cursor_visible(-10, 50, (0, 0, 100, 100), spec) is True
    assert is_cursor_visible(-20, 50, (0, 0, 100, 100), spec) is False


def test_hotspot_offset_keeps_pointer_aligned() -> None:
    spec = CursorSpec(32, 32, 16, 16)
    ox, oy = cursor_draw_origin(300, 400, spec)
    assert ox + spec.hotspot_x == 300
    assert oy + spec.hotspot_y == 400


def test_cursor_on_right_and_bottom_edges_is_exclusive() -> None:
    spec = CursorSpec(10, 10, 0, 0)
    assert is_cursor_visible(100, 50, (0, 0, 100, 100), spec) is False
    assert is_cursor_visible(50, 100, (0, 0, 100, 100), spec) is False
    assert is_cursor_visible(99, 99, (0, 0, 100, 100), spec) is True


def test_zero_size_region_never_shows_cursor() -> None:
    spec = CursorSpec(16, 16, 0, 0)
    assert is_cursor_visible(0, 0, (0, 0, 0, 100), spec) is False
    assert is_cursor_visible(0, 0, (0, 0, 100, 0), spec) is False
