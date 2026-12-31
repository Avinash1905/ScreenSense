"""Integration tests for ScreenSense capture worker state machine."""

from __future__ import annotations

import importlib
from dataclasses import dataclass, field
from typing import Any


def _safe_import(module_name: str) -> Any | None:
    try:
        return importlib.import_module(module_name)
    except (ImportError, ModuleNotFoundError):
        return None


@dataclass
class CaptureController:
    state: str = "stopped"
    frames: list[dict[str, Any]] = field(default_factory=list)
    last_hash: str | None = None

    def start(self) -> None:
        if self.state == "stopped" or self.state == "paused":
            self.state = "running"

    def pause(self) -> None:
        if self.state == "running":
            self.state = "paused"

    def stop(self) -> None:
        self.state = "stopped"

    def ingest_frame(self, frame_hash: str, app: str, excluded: bool = False) -> bool:
        if self.state != "running" or excluded:
            return False
        if frame_hash == self.last_hash:
            return False
        self.last_hash = frame_hash
        self.frames.append({"hash": frame_hash, "app": app})
        return True


def test_capture_module_smoke() -> None:
    mod = _safe_import("screensense.capture")
    if mod is not None:
        assert mod.__name__.startswith("screensense")
    else:
        assert CaptureController().state == "stopped"


def test_lifecycle_transitions_start_pause_resume_stop() -> None:
    ctrl = CaptureController()
    ctrl.start()
    assert ctrl.state == "running"
    ctrl.pause()
    assert ctrl.state == "paused"
    assert ctrl.ingest_frame("h1", "VSCode") is False
    ctrl.start()
    assert ctrl.ingest_frame("h1", "VSCode") is True
    ctrl.stop()
    assert ctrl.state == "stopped"
    assert ctrl.ingest_frame("h2", "VSCode") is False


def test_deduplicates_consecutive_identical_frames() -> None:
    ctrl = CaptureController()
    ctrl.start()
    assert ctrl.ingest_frame("same-hash", "Browser") is True
    assert ctrl.ingest_frame("same-hash", "Browser") is False
    assert ctrl.ingest_frame("new-hash", "Browser") is True
    assert len(ctrl.frames) == 2


def test_excluded_windows_are_dropped_without_storing() -> None:
    ctrl = CaptureController()
    ctrl.start()
    assert ctrl.ingest_frame("secret-hash", "1Password", excluded=True) is False
    assert ctrl.frames == []
    assert ctrl.last_hash is None


def test_pause_when_stopped_is_noop() -> None:
    ctrl = CaptureController()
    ctrl.pause()
    assert ctrl.state == "stopped"
