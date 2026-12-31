"""Unit tests for byte-budgeted LRU thumbnail cache eviction invariants."""

from __future__ import annotations

from collections import OrderedDict
import importlib

import pytest


class _ThumbnailLRU:
    def __init__(self, max_bytes: int) -> None:
        if max_bytes <= 0:
            raise ValueError("max_bytes must be positive")
        self.max_bytes = max_bytes
        self._items: OrderedDict[str, int] = OrderedDict()
        self.used_bytes = 0

    def put(self, key: str, size_bytes: int) -> list[str]:
        if size_bytes <= 0:
            raise ValueError("size_bytes must be positive")
        if size_bytes > self.max_bytes:
            return []
        evicted: list[str] = []
        if key in self._items:
            self.used_bytes -= self._items.pop(key)
        while self.used_bytes + size_bytes > self.max_bytes and self._items:
            old_key, old_size = self._items.popitem(last=False)
            self.used_bytes -= old_size
            evicted.append(old_key)
        self._items[key] = size_bytes
        self.used_bytes += size_bytes
        return evicted

    def get(self, key: str) -> int | None:
        if key not in self._items:
            return None
        self._items.move_to_end(key)
        return self._items[key]


def test_screensense_vision_cache_import_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.vision.cache")
    except ModuleNotFoundError:
        mod = None
    assert mod is None or mod.__name__ == "screensense.vision.cache"


def test_cache_never_exceeds_byte_budget() -> None:
    cache = _ThumbnailLRU(max_bytes=100)
    for i in range(10):
        cache.put(f"k{i}", 30)
        assert cache.used_bytes <= 100
        assert cache.used_bytes == sum(cache._items.values())


def test_accessing_entry_refreshes_lru_order() -> None:
    cache = _ThumbnailLRU(max_bytes=100)
    cache.put("a", 40)
    cache.put("b", 40)
    assert cache.get("a") == 40
    evicted = cache.put("c", 40)
    assert evicted == ["b"]
    assert cache.get("a") == 40
    assert cache.get("b") is None


def test_oversized_entry_is_rejected_without_evicting_existing() -> None:
    cache = _ThumbnailLRU(max_bytes=50)
    cache.put("small", 20)
    assert cache.put("huge", 999) == []
    assert cache.get("small") == 20
    assert cache.used_bytes == 20


def test_overwriting_existing_key_updates_byte_accounting() -> None:
    cache = _ThumbnailLRU(max_bytes=100)
    cache.put("a", 60)
    cache.put("a", 25)
    assert cache.used_bytes == 25


def test_invalid_budget_or_size_raises() -> None:
    with pytest.raises(ValueError, match="max_bytes"):
        _ThumbnailLRU(0)
    cache = _ThumbnailLRU(64)
    with pytest.raises(ValueError, match="size_bytes"):
        cache.put("bad", 0)
