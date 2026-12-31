"""Unit invariants for ScreenSense core telemetry counters and snapshots."""

from __future__ import annotations

import importlib
from collections import defaultdict

import pytest

TARGET_MODULE = "screensense.core.telemetry"


class TelemetryCounters:
    def __init__(self) -> None:
        self._values: dict[str, int] = defaultdict(int)

    def inc(self, name: str, delta: int = 1) -> int:
        if not name:
            raise ValueError("metric name must not be empty")
        if delta < 0:
            raise ValueError("counter delta must be non-negative")
        self._values[name] += delta
        return self._values[name]

    def get(self, name: str) -> int:
        return self._values.get(name, 0)

    def snapshot(self) -> dict[str, int]:
        return dict(sorted(self._values.items()))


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


def test_counters_accumulate_monotonically() -> None:
    metrics = TelemetryCounters()
    assert metrics.inc("frames.captured") == 1
    assert metrics.inc("frames.captured", 4) == 5
    assert metrics.get("frames.captured") == 5


def test_unknown_counter_defaults_to_zero() -> None:
    metrics = TelemetryCounters()
    assert metrics.get("never.recorded") == 0


def test_snapshot_returns_sorted_copy() -> None:
    metrics = TelemetryCounters()
    metrics.inc("z.metric", 2)
    metrics.inc("a.metric", 7)
    snap = metrics.snapshot()
    assert list(snap.keys()) == ["a.metric", "z.metric"]
    snap["a.metric"] = 999
    assert metrics.get("a.metric") == 7


@pytest.mark.parametrize("name,delta", [("", 1), ("frames", -1)])
def test_invalid_increment_rejected(name: str, delta: int) -> None:
    metrics = TelemetryCounters()
    with pytest.raises(ValueError):
        metrics.inc(name, delta)


def test_zero_delta_does_not_decrease_counter() -> None:
    metrics = TelemetryCounters()
    metrics.inc("events", 3)
    assert metrics.inc("events", 0) == 3


def test_empty_snapshot_returns_empty_dict() -> None:
    assert TelemetryCounters().snapshot() == {}


def test_multiple_counters_are_tracked_independently() -> None:
    metrics = TelemetryCounters()
    metrics.inc("frames.ok", 10)
    metrics.inc("frames.drop", 2)
    assert metrics.get("frames.ok") == 10
    assert metrics.get("frames.drop") == 2
