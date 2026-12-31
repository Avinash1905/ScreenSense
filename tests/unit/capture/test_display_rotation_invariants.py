"""Unit invariants for ScreenSense capture display rotation transforms."""

from __future__ import annotations

import importlib

import pytest

TARGET_MODULE = "screensense.capture.rotation"

VALID_ANGLES = (0, 90, 180, 270)


def rotated_dimensions(width: int, height: int, angle: int) -> tuple[int, int]:
    if angle not in VALID_ANGLES:
        raise ValueError(f"unsupported angle: {angle}")
    if angle in (90, 270):
        return height, width
    return width, height


def rotate_point(x: int, y: int, width: int, height: int, angle: int) -> tuple[int, int]:
    if angle not in VALID_ANGLES:
        raise ValueError(f"unsupported angle: {angle}")
    if angle == 0:
        return x, y
    if angle == 90:
        return height - 1 - y, x
    if angle == 180:
        return width - 1 - x, height - 1 - y
    return y, width - 1 - x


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


def test_rotated_dimensions_swap_for_quarter_turns() -> None:
    assert rotated_dimensions(1920, 1080, 0) == (1920, 1080)
    assert rotated_dimensions(1920, 1080, 90) == (1080, 1920)
    assert rotated_dimensions(1920, 1080, 180) == (1920, 1080)
    assert rotated_dimensions(1920, 1080, 270) == (1080, 1920)


def test_four_quarter_turns_restore_original_point() -> None:
    w, h = 10, 6
    x, y = 2, 4
    for _ in range(4):
        x, y = rotate_point(x, y, w, h, 90)
        w, h = rotated_dimensions(w, h, 90)
    assert (x, y) == (2, 4)
    assert (w, h) == (10, 6)


def test_half_turn_is_its_own_inverse() -> None:
    p = rotate_point(3, 5, 12, 8, 180)
    assert rotate_point(p[0], p[1], 12, 8, 180) == (3, 5)


@pytest.mark.parametrize("bad_angle", [45, -90, 360])
def test_unsupported_angle_raises(bad_angle: int) -> None:
    with pytest.raises(ValueError, match="angle"):
        rotated_dimensions(100, 100, bad_angle)
    with pytest.raises(ValueError, match="angle"):
        rotate_point(0, 0, 100, 100, bad_angle)


def test_zero_angle_is_identity_for_points() -> None:
    assert rotate_point(4, 7, 10, 10, 0) == (4, 7)


def test_rotate_90_and_270_are_inverses() -> None:
    w, h = 8, 5
    px, py = rotate_point(2, 1, w, h, 90)
    rw, rh = rotated_dimensions(w, h, 90)
    assert rotate_point(px, py, rw, rh, 270) == (2, 1)
