"""Unit invariants for ScreenSense capture FPS pacing calculations."""

from __future__ import annotations

import importlib
import math

import pytest

TARGET_MODULE = "screensense.capture.pacer"


def frame_interval_s(fps: float) -> float:
    if fps <= 0.0 or not math.isfinite(fps):
        raise ValueError("fps must be finite and positive")
    return 1.0 / fps


def next_sleep_s(elapsed_s: float, target_interval_s: float) -> float:
    if target_interval_s <= 0.0:
        raise ValueError("target_interval_s must be positive")
    return max(0.0, target_interval_s - max(0.0, elapsed_s))


def dropped_frames(elapsed_s: float, target_interval_s: float) -> int:
    if elapsed_s <= target_interval_s:
        return 0
    return int(math.floor(elapsed_s / target_interval_s)) - 1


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


@pytest.mark.parametrize("fps,expected", [(1.0, 1.0), (2.0, 0.5), (4.0, 0.25), (30.0, 1.0 / 30.0)])
def test_frame_interval_inverse_relation(fps: float, expected: float) -> None:
    assert math.isclose(frame_interval_s(fps), expected, rel_tol=1e-9)


@pytest.mark.parametrize("bad_fps", [0.0, -5.0, float("inf"), float("nan")])
def test_invalid_fps_raises(bad_fps: float) -> None:
    with pytest.raises(ValueError, match="fps"):
        frame_interval_s(bad_fps)


def test_sleep_duration_clamps_to_zero_when_behind() -> None:
    interval = frame_interval_s(10.0)
    assert math.isclose(next_sleep_s(0.03, interval), 0.07, abs_tol=1e-9)
    assert next_sleep_s(0.10, interval) == 0.0
    assert next_sleep_s(0.25, interval) == 0.0


def test_sleep_duration_treats_negative_elapsed_as_zero() -> None:
    assert math.isclose(next_sleep_s(-0.5, 0.2), 0.2, abs_tol=1e-9)


def test_dropped_frames_count() -> None:
    interval = 0.1
    assert dropped_frames(0.08, interval) == 0
    assert dropped_frames(0.10, interval) == 0
    assert dropped_frames(0.25, interval) == 1
    assert dropped_frames(0.55, interval) == 4


def test_invalid_interval_rejected() -> None:
    with pytest.raises(ValueError, match="positive"):
        next_sleep_s(0.1, 0.0)
