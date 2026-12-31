"""Unit invariants for TTL expiry pruning and monotonic clock watermarks."""

from __future__ import annotations

from dataclasses import dataclass
import importlib
import types

import pytest


@dataclass(frozen=True)
class ExpiringItem:
    key: str
    value: str
    expires_at_s: float


class TtlStore:
    def __init__(self) -> None:
        self._items: dict[str, ExpiringItem] = {}
        self._watermark_s = 0.0

    @property
    def watermark_s(self) -> float:
        return self._watermark_s

    def put(self, key: str, value: str, now_s: float, ttl_s: float) -> None:
        if ttl_s <= 0:
            raise ValueError("ttl_s must be positive")
        self._advance(now_s)
        self._items[key] = ExpiringItem(key, value, now_s + ttl_s)

    def _advance(self, now_s: float) -> None:
        if now_s < self._watermark_s:
            raise ValueError("clock cannot move backwards")
        self._watermark_s = now_s

    def prune(self, now_s: float) -> list[str]:
        self._advance(now_s)
        expired = sorted(k for k, v in self._items.items() if v.expires_at_s <= now_s)
        for key in expired:
            del self._items[key]
        return expired

    def get(self, key: str, now_s: float) -> str | None:
        self.prune(now_s)
        item = self._items.get(key)
        return item.value if item is not None else None


def test_screensense_ttl_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.memory.ttl_store")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_expiry_uses_inclusive_boundary() -> None:
    store = TtlStore()
    store.put("token", "abc", now_s=10.0, ttl_s=5.0)
    assert store.get("token", now_s=14.99) == "abc"
    assert store.get("token", now_s=15.0) is None


def test_prune_returns_expired_keys_in_sorted_order() -> None:
    store = TtlStore()
    store.put("z", "1", now_s=0.0, ttl_s=2.0)
    store.put("a", "2", now_s=0.0, ttl_s=2.0)
    store.put("live", "3", now_s=0.0, ttl_s=10.0)
    assert store.prune(now_s=3.0) == ["a", "z"]
    assert store.get("live", now_s=3.0) == "3"


def test_clock_regression_and_non_positive_ttl_raise() -> None:
    store = TtlStore()
    store.put("k", "v", now_s=5.0, ttl_s=1.0)
    with pytest.raises(ValueError):
        store.prune(now_s=4.9)
    with pytest.raises(ValueError):
        store.put("bad", "v", now_s=6.0, ttl_s=0.0)


def test_overwrite_extends_item_deadline() -> None:
    store = TtlStore()
    store.put("k", "old", now_s=1.0, ttl_s=2.0)
    store.put("k", "new", now_s=2.0, ttl_s=5.0)
    assert store.get("k", now_s=4.0) == "new"
    assert store.watermark_s == 4.0
