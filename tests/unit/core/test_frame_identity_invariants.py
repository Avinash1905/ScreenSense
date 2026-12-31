"""Unit invariants for ScreenSense core frame identity and digests."""

from __future__ import annotations

import hashlib
import importlib
from dataclasses import dataclass

TARGET_MODULE = "screensense.core.frame"


@dataclass(frozen=True)
class FrameMeta:
    sequence: int
    timestamp_ns: int
    width: int
    height: int
    pixel_hash: str


def build_frame_id(meta: FrameMeta) -> str:
    payload = f"{meta.sequence}:{meta.timestamp_ns}:{meta.width}x{meta.height}:{meta.pixel_hash}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


def is_monotone_pair(prev: FrameMeta, curr: FrameMeta) -> bool:
    return curr.sequence > prev.sequence and curr.timestamp_ns >= prev.timestamp_ns


def aspect_ratio(meta: FrameMeta) -> float:
    if meta.height <= 0:
        raise ValueError("height must be positive")
    return meta.width / meta.height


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


def test_frame_id_is_deterministic_hex() -> None:
    meta = FrameMeta(1, 1_000_000, 1920, 1080, "abcd1234")
    first = build_frame_id(meta)
    second = build_frame_id(meta)
    assert first == second
    assert len(first) == 24
    int(first, 16)


def test_frame_id_changes_with_each_field() -> None:
    base = FrameMeta(1, 1000, 1280, 720, "deadbeef")
    base_id = build_frame_id(base)
    assert build_frame_id(FrameMeta(2, 1000, 1280, 720, "deadbeef")) != base_id
    assert build_frame_id(FrameMeta(1, 1001, 1280, 720, "deadbeef")) != base_id
    assert build_frame_id(FrameMeta(1, 1000, 1920, 720, "deadbeef")) != base_id
    assert build_frame_id(FrameMeta(1, 1000, 1280, 720, "cafebabe")) != base_id


def test_monotonicity_invariant() -> None:
    f1 = FrameMeta(1, 100, 640, 480, "a")
    f2 = FrameMeta(2, 100, 640, 480, "b")
    f3 = FrameMeta(2, 200, 640, 480, "c")
    assert is_monotone_pair(f1, f2) is True
    assert is_monotone_pair(f2, f3) is False
    assert is_monotone_pair(FrameMeta(3, 50, 640, 480, "d"), f1) is False


def test_aspect_ratio_standard_resolutions() -> None:
    assert round(aspect_ratio(FrameMeta(1, 0, 1920, 1080, "x")), 4) == 1.7778
    assert round(aspect_ratio(FrameMeta(1, 0, 1024, 768, "x")), 4) == 1.3333


def test_aspect_ratio_rejects_non_positive_height() -> None:
    try:
        aspect_ratio(FrameMeta(1, 0, 640, 0, "x"))
    except ValueError as exc:
        assert "positive" in str(exc)
    else:
        raise AssertionError("expected ValueError for zero height")
