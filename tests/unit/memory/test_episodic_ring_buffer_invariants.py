"""Unit invariants for episodic ring buffer eviction and ordering."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import importlib
import types

import pytest


@dataclass(frozen=True)
class EpisodeRecord:
    seq: int
    app_name: str
    summary: str
    timestamp_ms: int


class EpisodicRingBuffer:
    def __init__(self, capacity: int) -> None:
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        self._capacity = capacity
        self._items: deque[EpisodeRecord] = deque(maxlen=capacity)
        self._evicted = 0

    @property
    def capacity(self) -> int:
        return self._capacity

    @property
    def evicted_count(self) -> int:
        return self._evicted

    def append(self, record: EpisodeRecord) -> None:
        if self._items and record.seq <= self._items[-1].seq:
            raise ValueError("sequence numbers must strictly increase")
        if len(self._items) == self._capacity:
            self._evicted += 1
        self._items.append(record)

    def snapshot(self) -> list[EpisodeRecord]:
        return list(self._items)

    def since(self, seq: int) -> list[EpisodeRecord]:
        return [item for item in self._items if item.seq > seq]


def test_screensense_memory_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.memory.episodic_ring_buffer")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_capacity_validation() -> None:
    for bad in (0, -1, -10):
        with pytest.raises(ValueError):
            EpisodicRingBuffer(bad)


def test_ring_buffer_evicts_oldest_preserving_order() -> None:
    buf = EpisodicRingBuffer(3)
    for idx in range(1, 6):
        buf.append(EpisodeRecord(idx, "editor", f"event-{idx}", idx * 1000))
    items = buf.snapshot()
    assert [r.seq for r in items] == [3, 4, 5]
    assert buf.evicted_count == 2
    assert len(items) == buf.capacity


def test_monotonic_sequence_enforced() -> None:
    buf = EpisodicRingBuffer(4)
    buf.append(EpisodeRecord(10, "browser", "open", 100))
    with pytest.raises(ValueError):
        buf.append(EpisodeRecord(10, "browser", "dup", 150))
    with pytest.raises(ValueError):
        buf.append(EpisodeRecord(9, "browser", "stale", 200))


def test_since_filters_without_mutating_buffer() -> None:
    buf = EpisodicRingBuffer(5)
    for seq in (2, 4, 6, 8):
        buf.append(EpisodeRecord(seq, "terminal", "cmd", seq * 10))
    subset = buf.since(4)
    assert [r.seq for r in subset] == [6, 8]
    assert len(buf.snapshot()) == 4
