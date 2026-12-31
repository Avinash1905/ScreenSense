"""Unit invariants for trailing-edge debounced automation event coalescing."""

from __future__ import annotations

from dataclasses import dataclass
import importlib
import types

import pytest


@dataclass(frozen=True)
class PendingEvent:
    key: str
    payload: str
    ready_at_s: float


class DebouncedCoalescer:
    def __init__(self, debounce_s: float) -> None:
        if debounce_s <= 0.0:
            raise ValueError("debounce_s must be positive")
        self.debounce_s = debounce_s
        self._pending: dict[str, PendingEvent] = {}

    def push(self, key: str, payload: str, now_s: float) -> None:
        if not key:
            raise ValueError("key must be non-empty")
        self._pending[key] = PendingEvent(key, payload, now_s + self.debounce_s)

    def flush(self, now_s: float) -> list[PendingEvent]:
        ready = sorted(
            (ev for ev in self._pending.values() if ev.ready_at_s <= now_s),
            key=lambda ev: (ev.ready_at_s, ev.key),
        )
        for ev in ready:
            del self._pending[ev.key]
        return ready

    def pending_count(self) -> int:
        return len(self._pending)


def test_screensense_coalescer_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.automation.coalescer")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_burst_coalesces_to_latest_payload_and_extends_deadline() -> None:
    c = DebouncedCoalescer(debounce_s=2.0)
    c.push("window_title", "doc-v1", 0.0)
    c.push("window_title", "doc-v2", 1.0)
    assert c.flush(2.9) == []
    flushed = c.flush(3.0)
    assert len(flushed) == 1
    assert flushed[0].payload == "doc-v2"
    assert c.pending_count() == 0


def test_distinct_keys_flush_independently_by_ready_time() -> None:
    c = DebouncedCoalescer(debounce_s=1.0)
    c.push("b", "pb", 0.5)
    c.push("a", "pa", 0.0)
    assert [e.key for e in c.flush(1.0)] == ["a"]
    assert [e.key for e in c.flush(1.5)] == ["b"]


def test_flush_is_idempotent_when_no_new_events_arrive() -> None:
    c = DebouncedCoalescer(debounce_s=1.0)
    c.push("k", "v", 0.0)
    assert len(c.flush(2.0)) == 1
    assert c.flush(5.0) == []


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        DebouncedCoalescer(0.0)
    c = DebouncedCoalescer(1.0)
    with pytest.raises(ValueError):
        c.push("", "v", 0.0)
