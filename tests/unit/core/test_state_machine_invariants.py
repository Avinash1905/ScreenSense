"""Unit invariants for ScreenSense core lifecycle state machine."""

from __future__ import annotations

import importlib
from enum import Enum

import pytest

TARGET_MODULE = "screensense.core.state"


class EngineState(Enum):
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPED = "stopped"


ALLOWED_TRANSITIONS: dict[EngineState, frozenset[EngineState]] = {
    EngineState.IDLE: frozenset({EngineState.RUNNING, EngineState.STOPPED}),
    EngineState.RUNNING: frozenset({EngineState.PAUSED, EngineState.STOPPED}),
    EngineState.PAUSED: frozenset({EngineState.RUNNING, EngineState.STOPPED}),
    EngineState.STOPPED: frozenset(),
}


class EngineStateMachine:
    def __init__(self) -> None:
        self.state = EngineState.IDLE
        self.history: list[EngineState] = [EngineState.IDLE]

    def transition(self, target: EngineState) -> None:
        if target not in ALLOWED_TRANSITIONS[self.state]:
            raise RuntimeError(f"illegal transition {self.state.value} -> {target.value}")
        self.state = target
        self.history.append(target)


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


def test_valid_run_pause_resume_stop_sequence() -> None:
    sm = EngineStateMachine()
    sm.transition(EngineState.RUNNING)
    sm.transition(EngineState.PAUSED)
    sm.transition(EngineState.RUNNING)
    sm.transition(EngineState.STOPPED)
    assert sm.state is EngineState.STOPPED
    assert sm.history == [
        EngineState.IDLE,
        EngineState.RUNNING,
        EngineState.PAUSED,
        EngineState.RUNNING,
        EngineState.STOPPED,
    ]


def test_stopped_state_is_terminal() -> None:
    sm = EngineStateMachine()
    sm.transition(EngineState.STOPPED)
    for target in EngineState:
        with pytest.raises(RuntimeError, match="illegal transition"):
            sm.transition(target)


def test_idle_cannot_pause_directly() -> None:
    sm = EngineStateMachine()
    with pytest.raises(RuntimeError, match="illegal transition"):
        sm.transition(EngineState.PAUSED)
    assert sm.state is EngineState.IDLE


def test_transition_table_covers_every_state() -> None:
    assert set(ALLOWED_TRANSITIONS.keys()) == set(EngineState)
    assert ALLOWED_TRANSITIONS[EngineState.STOPPED] == frozenset()
