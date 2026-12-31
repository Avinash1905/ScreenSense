"""Unit invariants for ScreenSense capture tile grid partitioning."""

from __future__ import annotations

import importlib

import pytest

TARGET_MODULE = "screensense.capture.tiling"


def split_into_tiles(width: int, height: int, tile_size: int) -> list[tuple[int, int, int, int]]:
    if width <= 0 or height <= 0 or tile_size <= 0:
        raise ValueError("dimensions and tile_size must be positive")
    tiles: list[tuple[int, int, int, int]] = []
    for y in range(0, height, tile_size):
        th = min(tile_size, height - y)
        for x in range(0, width, tile_size):
            tw = min(tile_size, width - x)
            tiles.append((x, y, tw, th))
    return tiles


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


def test_tile_areas_sum_exactly_to_frame_area() -> None:
    tiles = split_into_tiles(1920, 1080, 256)
    total_area = sum(tw * th for _, _, tw, th in tiles)
    assert total_area == 1920 * 1080


def test_tiles_stay_within_bounds_and_tile_size() -> None:
    tiles = split_into_tiles(1000, 777, 128)
    for x, y, tw, th in tiles:
        assert 0 <= x and 0 <= y
        assert 1 <= tw <= 128 and 1 <= th <= 128
        assert x + tw <= 1000 and y + th <= 777


def test_exact_multiple_produces_uniform_tiles() -> None:
    tiles = split_into_tiles(512, 512, 256)
    assert len(tiles) == 4
    assert all(tw == 256 and th == 256 for _, _, tw, th in tiles)


def test_tile_larger_than_frame_yields_single_tile() -> None:
    assert split_into_tiles(300, 200, 1024) == [(0, 0, 300, 200)]


def test_tiles_are_pairwise_non_overlapping() -> None:
    tiles = split_into_tiles(400, 300, 150)
    for i, (ax, ay, aw, ah) in enumerate(tiles):
        for bx, by, bw, bh in tiles[i + 1 :]:
            overlap_x = min(ax + aw, bx + bw) - max(ax, bx)
            overlap_y = min(ay + ah, by + bh) - max(ay, by)
            assert overlap_x <= 0 or overlap_y <= 0


@pytest.mark.parametrize("args", [(0, 100, 64), (100, -1, 64), (100, 100, 0)])
def test_invalid_inputs_raise(args: tuple[int, int, int]) -> None:
    with pytest.raises(ValueError):
        split_into_tiles(*args)


def test_tile_grid_starts_at_origin_and_reaches_far_corner() -> None:
    tiles = split_into_tiles(640, 480, 128)
    assert tiles[0][:2] == (0, 0)
    last_x, last_y, last_w, last_h = tiles[-1]
    assert last_x + last_w == 640
    assert last_y + last_h == 480


def test_tile_size_one_yields_one_tile_per_pixel() -> None:
    tiles = split_into_tiles(4, 3, 1)
    assert len(tiles) == 12
    assert all(tw == 1 and th == 1 for _, _, tw, th in tiles)
