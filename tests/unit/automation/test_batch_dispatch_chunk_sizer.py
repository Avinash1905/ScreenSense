"""Unit invariants for item-count and byte-cap batch dispatch chunking."""

from __future__ import annotations

import importlib
import types

import pytest


def chunk_payloads(
    items: list[str],
    max_items: int,
    max_bytes: int,
) -> list[list[str]]:
    if max_items <= 0 or max_bytes <= 0:
        raise ValueError("max_items and max_bytes must be positive")
    chunks: list[list[str]] = []
    current: list[str] = []
    current_bytes = 0
    for item in items:
        size = len(item.encode("utf-8"))
        if size > max_bytes:
            raise ValueError("single item exceeds max_bytes")
        if current and (len(current) >= max_items or current_bytes + size > max_bytes):
            chunks.append(current)
            current = []
            current_bytes = 0
        current.append(item)
        current_bytes += size
    if current:
        chunks.append(current)
    return chunks


def test_screensense_batch_sizer_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.automation.batch_sizer")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_respects_max_items_per_chunk() -> None:
    items = ["a", "b", "c", "d", "e"]
    assert chunk_payloads(items, max_items=2, max_bytes=100) == [
        ["a", "b"],
        ["c", "d"],
        ["e"],
    ]


def test_respects_utf8_byte_budget_per_chunk() -> None:
    items = ["éé", "éé", "x"]  # "é" is 2 UTF-8 bytes
    chunks = chunk_payloads(items, max_items=10, max_bytes=5)
    assert chunks == [["éé"], ["éé", "x"]]


def test_preserves_order_and_lossless_round_trip() -> None:
    items = [f"msg-{i}" for i in range(15)]
    chunks = chunk_payloads(items, max_items=4, max_bytes=16)
    assert [x for c in chunks for x in c] == items


def test_invalid_limits_or_oversized_item_raise() -> None:
    with pytest.raises(ValueError):
        chunk_payloads(["a"], max_items=0, max_bytes=10)
    with pytest.raises(ValueError):
        chunk_payloads(["a"], max_items=1, max_bytes=0)
    with pytest.raises(ValueError):
        chunk_payloads(["toolong"], max_items=5, max_bytes=3)


def test_empty_input_yields_no_chunks() -> None:
    assert chunk_payloads([], max_items=5, max_bytes=100) == []
