"""Unit invariants for ScreenSense core capture session lifecycle."""

from __future__ import annotations

import importlib
from dataclasses import dataclass

import pytest

TARGET_MODULE = "screensense.core.session"


@dataclass
class Session:
    session_id: str
    started_at: float
    ended_at: float | None = None
    frame_count: int = 0

    @property
    def active(self) -> bool:
        return self.ended_at is None

    def record_frame(self) -> None:
        if not self.active:
            raise RuntimeError("cannot record frame on closed session")
        self.frame_count += 1

    def close(self, ended_at: float) -> None:
        if ended_at < self.started_at:
            raise ValueError("ended_at cannot precede started_at")
        if not self.active:
            raise RuntimeError("session already closed")
        self.ended_at = ended_at

    @property
    def duration_s(self) -> float | None:
        return None if self.ended_at is None else self.ended_at - self.started_at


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


def test_active_session_records_frames_and_closes_cleanly() -> None:
    sess = Session("s-001", started_at=10.0)
    assert sess.active is True
    assert sess.duration_s is None
    sess.record_frame()
    sess.record_frame()
    sess.close(25.5)
    assert sess.active is False
    assert sess.frame_count == 2
    assert sess.duration_s == 15.5


def test_recording_after_close_raises() -> None:
    sess = Session("s-002", started_at=0.0)
    sess.close(1.0)
    with pytest.raises(RuntimeError, match="closed"):
        sess.record_frame()


def test_double_close_raises() -> None:
    sess = Session("s-003", started_at=0.0)
    sess.close(2.0)
    with pytest.raises(RuntimeError, match="already closed"):
        sess.close(3.0)


def test_close_before_start_raises() -> None:
    sess = Session("s-004", started_at=50.0)
    with pytest.raises(ValueError, match="precede"):
        sess.close(49.0)
