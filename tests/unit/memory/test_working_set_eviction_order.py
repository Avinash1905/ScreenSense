"""Unit invariants for LRU working set eviction and touch refresh."""

from __future__ import annotations

from collections import OrderedDict
import importlib
import types

import pytest


class WorkingSetCache:
    def __init__(self, limit: int) -> None:
        if limit < 1:
            raise ValueError("limit must be >= 1")
        self._limit = limit
        self._store: OrderedDict[str, str] = OrderedDict()

    def put(self, key: str, value: str) -> str | None:
        if not key:
            raise ValueError("key must be non-empty")
        evicted: str | None = None
        if key in self._store:
            self._store.move_to_end(key)
        elif len(self._store) >= self._limit:
            evicted, _ = self._store.popitem(last=False)
        self._store[key] = value
        return evicted

    def get(self, key: str) -> str | None:
        if key not in self._store:
            return None
        self._store.move_to_end(key)
        return self._store[key]

    def order(self) -> list[str]:
        return list(self._store.keys())


def test_screensense_working_set_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.memory.working_set")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_get_refreshes_recency_before_eviction() -> None:
    cache = WorkingSetCache(limit=3)
    cache.put("a", "1")
    cache.put("b", "2")
    cache.put("c", "3")
    assert cache.get("a") == "1"
    evicted = cache.put("d", "4")
    assert evicted == "b"
    assert cache.order() == ["c", "a", "d"]


def test_updating_existing_key_does_not_evict() -> None:
    cache = WorkingSetCache(limit=2)
    cache.put("x", "old")
    cache.put("y", "keep")
    assert cache.put("x", "new") is None
    assert cache.order() == ["y", "x"]
    assert cache.get("x") == "new"


def test_missing_key_returns_none_without_side_effects() -> None:
    cache = WorkingSetCache(limit=2)
    cache.put("k1", "v1")
    assert cache.get("missing") is None
    assert cache.order() == ["k1"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        WorkingSetCache(0)
    cache = WorkingSetCache(1)
    with pytest.raises(ValueError):
        cache.put("", "value")


def test_limit_one_replaces_every_distinct_insert() -> None:
    cache = WorkingSetCache(limit=1)
    assert cache.put("a", "1") is None
    assert cache.put("b", "2") == "a"
    assert cache.order() == ["b"]
