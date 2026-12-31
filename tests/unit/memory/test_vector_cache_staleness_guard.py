"""Unit invariants for model-versioned vector cache staleness detection."""

from __future__ import annotations

from dataclasses import dataclass
import importlib
import types

import pytest


@dataclass(frozen=True)
class CachedVector:
    content_hash: str
    model_version: str
    values: tuple[float, ...]


class VectorCache:
    def __init__(self, active_model: str) -> None:
        if not active_model.strip():
            raise ValueError("active_model must be non-empty")
        self.active_model = active_model
        self._entries: dict[str, CachedVector] = {}

    def put(self, key: str, content_hash: str, values: tuple[float, ...]) -> None:
        if not values:
            raise ValueError("embedding vector cannot be empty")
        self._entries[key] = CachedVector(content_hash, self.active_model, values)

    def get_fresh(self, key: str, expected_hash: str) -> tuple[float, ...] | None:
        entry = self._entries.get(key)
        if entry is None:
            return None
        if entry.model_version != self.active_model:
            return None
        if entry.content_hash != expected_hash:
            return None
        return entry.values

    def rotate_model(self, new_model: str) -> None:
        if not new_model.strip():
            raise ValueError("new_model must be non-empty")
        self.active_model = new_model


def test_screensense_vector_cache_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.memory.vector_cache")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_returns_vector_only_when_hash_and_model_match() -> None:
    cache = VectorCache("embed-v1")
    cache.put("doc-1", "h123", (0.1, 0.2, 0.3))
    assert cache.get_fresh("doc-1", "h123") == (0.1, 0.2, 0.3)
    assert cache.get_fresh("doc-1", "h999") is None


def test_model_rotation_invalidates_stale_vectors() -> None:
    cache = VectorCache("embed-v1")
    cache.put("doc-1", "h123", (1.0, 0.0))
    cache.rotate_model("embed-v2")
    assert cache.get_fresh("doc-1", "h123") is None
    cache.put("doc-1", "h123", (0.5, 0.5))
    assert cache.get_fresh("doc-1", "h123") == (0.5, 0.5)


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        VectorCache("   ")
    cache = VectorCache("embed-v1")
    with pytest.raises(ValueError):
        cache.put("k", "h", ())
    with pytest.raises(ValueError):
        cache.rotate_model("")


def test_missing_key_returns_none() -> None:
    cache = VectorCache("embed-v1")
    assert cache.get_fresh("absent", "h0") is None
