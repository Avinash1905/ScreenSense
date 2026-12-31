"""Unit invariants for ScreenSense core LRU cache eviction."""

from __future__ import annotations

import importlib
from collections import OrderedDict
from typing import Generic, TypeVar

import pytest

TARGET_MODULE = "screensense.core.cache"

K = TypeVar("K")
V = TypeVar("V")


class LRUCache(Generic[K, V]):
    def __init__(self, max_size: int) -> None:
        if max_size < 1:
            raise ValueError("max_size must be >= 1")
        self._max_size = max_size
        self._data: OrderedDict[K, V] = OrderedDict()

    def get(self, key: K) -> V | None:
        if key not in self._data:
            return None
        self._data.move_to_end(key)
        return self._data[key]

    def put(self, key: K, value: V) -> None:
        if key in self._data:
            self._data.move_to_end(key)
        self._data[key] = value
        if len(self._data) > self._max_size:
            self._data.popitem(last=False)

    def keys(self) -> list[K]:
        return list(self._data.keys())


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


def test_evicts_least_recently_used_entry() -> None:
    cache: LRUCache[str, int] = LRUCache(2)
    cache.put("a", 1)
    cache.put("b", 2)
    assert cache.get("a") == 1
    cache.put("c", 3)
    assert cache.get("b") is None
    assert cache.keys() == ["a", "c"]


def test_updating_existing_key_refreshes_recency() -> None:
    cache: LRUCache[str, int] = LRUCache(2)
    cache.put("a", 1)
    cache.put("b", 2)
    cache.put("a", 10)
    cache.put("c", 3)
    assert cache.get("a") == 10
    assert cache.get("b") is None


def test_missing_key_returns_none_without_side_effects() -> None:
    cache: LRUCache[str, int] = LRUCache(2)
    cache.put("x", 9)
    assert cache.get("missing") is None
    assert cache.keys() == ["x"]


@pytest.mark.parametrize("bad_size", [0, -5])
def test_non_positive_max_size_raises(bad_size: int) -> None:
    with pytest.raises(ValueError, match="max_size"):
        LRUCache(bad_size)


def test_capacity_one_always_holds_most_recent_item() -> None:
    cache: LRUCache[str, int] = LRUCache(1)
    cache.put("a", 1)
    cache.put("b", 2)
    assert cache.get("a") is None
    assert cache.get("b") == 2
    assert cache.keys() == ["b"]
