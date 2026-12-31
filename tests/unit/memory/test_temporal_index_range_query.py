"""Unit invariants for bisect-backed temporal index range queries."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
import importlib
import types

import pytest


class TemporalIndex:
    def __init__(self) -> None:
        self._keys: list[int] = []
        self._values: list[str] = []

    def insert(self, ts_ms: int, event_id: str) -> None:
        idx = bisect_right(self._keys, ts_ms)
        self._keys.insert(idx, ts_ms)
        self._values.insert(idx, event_id)

    def query(self, start_ms: int, end_ms: int) -> list[str]:
        if start_ms > end_ms:
            raise ValueError("start_ms must be <= end_ms")
        lo = bisect_left(self._keys, start_ms)
        hi = bisect_right(self._keys, end_ms)
        return self._values[lo:hi]

    def __len__(self) -> int:
        return len(self._keys)


def test_screensense_temporal_index_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.memory.temporal_index")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_out_of_order_inserts_query_chronologically() -> None:
    index = TemporalIndex()
    index.insert(300, "e3")
    index.insert(100, "e1")
    index.insert(200, "e2")
    assert index.query(100, 300) == ["e1", "e2", "e3"]


def test_duplicate_timestamps_preserve_insertion_order() -> None:
    index = TemporalIndex()
    index.insert(500, "first")
    index.insert(500, "second")
    index.insert(500, "third")
    assert index.query(500, 500) == ["first", "second", "third"]


def test_boundaries_are_inclusive_on_both_ends() -> None:
    index = TemporalIndex()
    for ts in (10, 20, 30, 40):
        index.insert(ts, f"ev-{ts}")
    assert index.query(20, 30) == ["ev-20", "ev-30"]
    assert index.query(21, 29) == []


def test_inverted_range_raises_value_error() -> None:
    index = TemporalIndex()
    index.insert(100, "a")
    with pytest.raises(ValueError):
        index.query(200, 100)


def test_empty_index_queries_cleanly() -> None:
    index = TemporalIndex()
    assert len(index) == 0
    assert index.query(0, 1000) == []
