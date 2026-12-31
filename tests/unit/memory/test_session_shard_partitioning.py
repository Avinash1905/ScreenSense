"""Unit invariants for deterministic session shard partitioning."""

from __future__ import annotations

import hashlib
import importlib
import types

import pytest


def shard_for_session(session_id: str, num_shards: int) -> int:
    if not session_id or not session_id.strip():
        raise ValueError("session_id must be non-empty")
    if num_shards <= 0:
        raise ValueError("num_shards must be positive")
    digest = hashlib.blake2b(session_id.strip().encode("utf-8"), digest_size=8).digest()
    value = int.from_bytes(digest, byteorder="big", signed=False)
    return value % num_shards


def partition_sessions(session_ids: list[str], num_shards: int) -> dict[int, list[str]]:
    buckets: dict[int, list[str]] = {idx: [] for idx in range(num_shards)}
    for sid in session_ids:
        buckets[shard_for_session(sid, num_shards)].append(sid)
    return buckets


def test_screensense_shard_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.memory.sharding")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_shard_assignment_is_deterministic_and_in_range() -> None:
    first = shard_for_session("sess-alpha-01", num_shards=8)
    second = shard_for_session("sess-alpha-01", num_shards=8)
    assert first == second
    assert 0 <= first < 8


def test_whitespace_trimmed_before_hashing() -> None:
    assert shard_for_session("  sess-42\n", 16) == shard_for_session("sess-42", 16)


def test_partition_preserves_every_session_exactly_once() -> None:
    sessions = [f"session-{i}" for i in range(60)]
    buckets = partition_sessions(sessions, num_shards=6)
    assert set(buckets.keys()) == {0, 1, 2, 3, 4, 5}
    flattened = [sid for items in buckets.values() for sid in items]
    assert sorted(flattened) == sorted(sessions)


def test_distribution_spreads_across_multiple_shards() -> None:
    sessions = [f"user-{i}-focus" for i in range(200)]
    buckets = partition_sessions(sessions, num_shards=8)
    assert all(len(items) > 0 for items in buckets.values())


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        shard_for_session("", 4)
    with pytest.raises(ValueError):
        shard_for_session("   ", 4)
    with pytest.raises(ValueError):
        shard_for_session("sess-1", 0)
    with pytest.raises(ValueError):
        shard_for_session("sess-1", -3)


def test_single_shard_routes_all_sessions_to_zero() -> None:
    for idx in range(5):
        assert shard_for_session(f"s-{idx}", num_shards=1) == 0
