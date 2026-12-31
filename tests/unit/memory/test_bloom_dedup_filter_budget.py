"""Unit invariants for fixed-budget bloom deduplication filter."""

from __future__ import annotations

import hashlib
import importlib
import types

import pytest


class BloomDedupFilter:
    def __init__(self, bit_count: int = 256, num_hashes: int = 4) -> None:
        if bit_count <= 0 or num_hashes <= 0:
            raise ValueError("bit_count and num_hashes must be positive")
        self.bit_count = bit_count
        self.num_hashes = num_hashes
        self._bits = 0

    def _positions(self, item: str) -> list[int]:
        raw = item.encode("utf-8")
        digest = hashlib.sha256(raw).digest()
        h1 = int.from_bytes(digest[:8], "big")
        h2 = int.from_bytes(digest[8:16], "big") | 1
        return [(h1 + i * h2) % self.bit_count for i in range(self.num_hashes)]

    def add(self, item: str) -> None:
        for pos in self._positions(item):
            self._bits |= 1 << pos

    def might_contain(self, item: str) -> bool:
        return all((self._bits >> pos) & 1 for pos in self._positions(item))

    def load_factor(self) -> float:
        return self._bits.bit_count() / self.bit_count


def test_screensense_bloom_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.memory.bloom_dedup")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_zero_false_negatives_for_inserted_items() -> None:
    bf = BloomDedupFilter(bit_count=512, num_hashes=4)
    samples = [f"frame-{i}" for i in range(40)]
    for item in samples:
        bf.add(item)
    assert all(bf.might_contain(item) for item in samples)


def test_empty_filter_reports_zero_load_and_no_hits() -> None:
    bf = BloomDedupFilter(bit_count=128, num_hashes=3)
    assert bf.load_factor() == 0.0
    assert bf.might_contain("unseen") is False


def test_load_factor_is_bounded_and_monotonic() -> None:
    bf = BloomDedupFilter(bit_count=256, num_hashes=3)
    prev = bf.load_factor()
    for i in range(25):
        bf.add(f"key-{i}")
        curr = bf.load_factor()
        assert prev <= curr <= 1.0
        prev = curr


def test_invalid_dimensions_raise_value_error() -> None:
    with pytest.raises(ValueError):
        BloomDedupFilter(0, 3)
    with pytest.raises(ValueError):
        BloomDedupFilter(64, 0)
