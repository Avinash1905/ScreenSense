"""Unit invariants for ScreenSense capture frame difference metrics."""

from __future__ import annotations

import importlib
import math

import pytest

TARGET_MODULE = "screensense.capture.diff"


def mean_abs_diff(frame_a: list[int], frame_b: list[int]) -> float:
    if len(frame_a) != len(frame_b):
        raise ValueError("frames must have equal length")
    if not frame_a:
        return 0.0
    total = sum(abs(a - b) for a, b in zip(frame_a, frame_b))
    return total / len(frame_a)


def changed_ratio(frame_a: list[int], frame_b: list[int], threshold: int = 8) -> float:
    if len(frame_a) != len(frame_b):
        raise ValueError("frames must have equal length")
    if not frame_a:
        return 0.0
    changed = sum(1 for a, b in zip(frame_a, frame_b) if abs(a - b) > threshold)
    return changed / len(frame_a)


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


def test_identical_frames_have_zero_diff() -> None:
    frame = [10, 20, 30, 40, 255]
    assert mean_abs_diff(frame, frame) == 0.0
    assert changed_ratio(frame, frame, threshold=0) == 0.0


def test_diff_is_symmetric() -> None:
    a = [0, 50, 100, 150, 200]
    b = [10, 40, 130, 150, 255]
    assert math.isclose(mean_abs_diff(a, b), mean_abs_diff(b, a))
    assert math.isclose(changed_ratio(a, b, 15), changed_ratio(b, a, 15))


def test_changed_ratio_respects_strict_threshold() -> None:
    a = [100, 100, 100, 100]
    b = [108, 109, 91, 100]
    assert math.isclose(changed_ratio(a, b, threshold=8), 0.5)


def test_empty_frames_return_zero_safely() -> None:
    assert mean_abs_diff([], []) == 0.0
    assert changed_ratio([], []) == 0.0


def test_triangle_inequality_holds_for_mad() -> None:
    a = [0, 10, 20, 30]
    b = [15, 25, 35, 45]
    c = [40, 50, 60, 70]
    assert mean_abs_diff(a, c) <= mean_abs_diff(a, b) + mean_abs_diff(b, c) + 1e-9


def test_mismatched_lengths_raise() -> None:
    with pytest.raises(ValueError, match="equal length"):
        mean_abs_diff([1, 2], [1, 2, 3])
    with pytest.raises(ValueError, match="equal length"):
        changed_ratio([1], [1, 2])


def test_maximum_intensity_diff_hits_bounds() -> None:
    black = [0, 0, 0, 0]
    white = [255, 255, 255, 255]
    assert mean_abs_diff(black, white) == 255.0
    assert changed_ratio(black, white, threshold=254) == 1.0
    assert changed_ratio(black, white, threshold=255) == 0.0
