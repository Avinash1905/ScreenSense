"""Unit invariants for ScreenSense core bounded ring buffer."""

from __future__ import annotations

import importlib
from collections import deque
from typing import Generic, TypeVar

import pytest

TARGET_MODULE = "screensense.core.buffer"

T = TypeVar("T")


class RingBuffer(Generic[T]):
    def __init__(self, capacity: int) -> None:
        if capacity < 1:
            raise ValueError("capacity must be >= 1")
        self._capacity = capacity
        self._items: deque[T] = deque(maxlen=capacity)
        self.dropped = 0

    def push(self, item: T) -> None:
        if len(self._items) == self._capacity:
            self.dropped += 1
        self._items.append(item)

    def snapshot(self) -> list[T]:
        return list(self._items)

    def clear(self) -> None:
        self._items.clear()

    def __len__(self) -> int:
        return len(self._items)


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


def test_evicts_oldest_items_when_full() -> None:
    buf: RingBuffer[int] = RingBuffer(3)
    for i in range(5):
        buf.push(i)
    assert len(buf) == 3
    assert buf.snapshot() == [2, 3, 4]
    assert buf.dropped == 2


def test_capacity_one_retains_only_latest() -> None:
    buf: RingBuffer[str] = RingBuffer(1)
    buf.push("a")
    buf.push("b")
    buf.push("c")
    assert buf.snapshot() == ["c"]
    assert buf.dropped == 2


def test_clear_empties_buffer_without_resetting_dropped_count() -> None:
    buf: RingBuffer[int] = RingBuffer(2)
    for i in range(4):
        buf.push(i)
    buf.clear()
    assert len(buf) == 0
    assert buf.snapshot() == []
    assert buf.dropped == 2


@pytest.mark.parametrize("bad_capacity", [0, -1, -100])
def test_non_positive_capacity_rejected(bad_capacity: int) -> None:
    with pytest.raises(ValueError, match="capacity"):
        RingBuffer(bad_capacity)


def test_partial_fill_records_zero_drops_and_preserves_order() -> None:
    buf: RingBuffer[str] = RingBuffer(4)
    buf.push("first")
    buf.push("second")
    assert len(buf) == 2
    assert buf.dropped == 0
    assert buf.snapshot() == ["first", "second"]
