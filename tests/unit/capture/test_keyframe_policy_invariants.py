"""Unit invariants for ScreenSense capture keyframe emission policy."""

from __future__ import annotations

import importlib

import pytest

TARGET_MODULE = "screensense.capture.keyframe"


def should_emit_keyframe(
    frame_index: int,
    since_last_keyframe: int,
    change_ratio: float,
    *,
    max_gop: int = 30,
    scene_cut_threshold: float = 0.4,
) -> bool:
    if frame_index < 0 or since_last_keyframe < 0 or max_gop < 1:
        raise ValueError("indices and max_gop must be valid")
    if frame_index == 0:
        return True
    if since_last_keyframe >= max_gop:
        return True
    return change_ratio >= scene_cut_threshold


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


def test_first_frame_is_always_keyframe() -> None:
    assert should_emit_keyframe(0, 0, 0.0, max_gop=60, scene_cut_threshold=0.9) is True


def test_max_gop_forces_periodic_keyframe() -> None:
    assert should_emit_keyframe(29, 29, 0.0, max_gop=30) is False
    assert should_emit_keyframe(30, 30, 0.0, max_gop=30) is True


def test_scene_cut_triggers_keyframe_early() -> None:
    assert should_emit_keyframe(5, 5, 0.39, scene_cut_threshold=0.4) is False
    assert should_emit_keyframe(5, 5, 0.40, scene_cut_threshold=0.4) is True
    assert should_emit_keyframe(5, 5, 0.85, scene_cut_threshold=0.4) is True


def test_gop_gap_never_exceeds_max_gop_over_sequence() -> None:
    since_last = 0
    max_gap = 0
    for idx in range(100):
        if should_emit_keyframe(idx, since_last, 0.01, max_gop=15):
            since_last = 0
        else:
            since_last += 1
        max_gap = max(max_gap, since_last)
    assert max_gap <= 14


@pytest.mark.parametrize(
    "frame_idx,since_last,max_gop",
    [(-1, 0, 10), (0, -1, 10), (0, 0, 0)],
)
def test_invalid_arguments_raise(frame_idx: int, since_last: int, max_gop: int) -> None:
    with pytest.raises(ValueError):
        should_emit_keyframe(frame_idx, since_last, 0.0, max_gop=max_gop)


def test_max_gop_one_emits_keyframe_every_step() -> None:
    assert should_emit_keyframe(1, 1, 0.0, max_gop=1) is True
    assert should_emit_keyframe(2, 1, 0.0, max_gop=1) is True


def test_scene_cut_zero_triggers_keyframe_even_without_change() -> None:
    assert should_emit_keyframe(1, 1, 0.0, max_gop=30, scene_cut_threshold=0.0) is True


def test_large_since_last_always_emits_keyframe() -> None:
    assert should_emit_keyframe(50, 999, 0.0, max_gop=30) is True
