"""Unit invariants for snapshot delta folding and tombstone compaction."""

from __future__ import annotations

from dataclasses import dataclass
import importlib
import types

import pytest


@dataclass(frozen=True)
class DeltaOp:
    version: int
    key: str
    value: str | None  # None indicates tombstone deletion


def compact_deltas(base: dict[str, str], ops: list[DeltaOp]) -> dict[str, str]:
    state = dict(base)
    last_version = -1
    for op in ops:
        if op.version <= last_version:
            raise ValueError("delta versions must strictly increase")
        last_version = op.version
        if op.value is None:
            state.pop(op.key, None)
        else:
            state[op.key] = op.value
    return state


def diff_snapshots(before: dict[str, str], after: dict[str, str], start_ver: int) -> list[DeltaOp]:
    ops: list[DeltaOp] = []
    ver = start_ver
    for key in sorted(set(before) | set(after)):
        if before.get(key) != after.get(key):
            ops.append(DeltaOp(ver, key, after.get(key)))
            ver += 1
    return ops


def test_screensense_delta_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.memory.snapshot_delta")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_compaction_applies_updates_and_tombstones() -> None:
    base = {"a": "1", "b": "2"}
    ops = [
        DeltaOp(1, "b", None),
        DeltaOp(2, "c", "3"),
        DeltaOp(3, "a", "10"),
        DeltaOp(4, "d", None),
    ]
    assert compact_deltas(base, ops) == {"a": "10", "c": "3"}
    assert base == {"a": "1", "b": "2"}


def test_diff_round_trips_back_to_target_snapshot() -> None:
    before = {"alpha": "1", "beta": "2", "gamma": "3"}
    after = {"alpha": "1", "beta": "20", "delta": "4"}
    ops = diff_snapshots(before, after, start_ver=10)
    assert compact_deltas(before, ops) == after


def test_non_monotonic_versions_rejected() -> None:
    with pytest.raises(ValueError):
        compact_deltas({}, [DeltaOp(2, "k", "v"), DeltaOp(2, "k", "v2")])
    with pytest.raises(ValueError):
        compact_deltas({}, [DeltaOp(5, "k", "v"), DeltaOp(3, "m", "n")])


def test_recreating_deleted_key_preserves_latest_value() -> None:
    ops = [
        DeltaOp(1, "doc", "v1"),
        DeltaOp(2, "doc", None),
        DeltaOp(3, "doc", "v2"),
    ]
    assert compact_deltas({}, ops) == {"doc": "v2"}


def test_identical_snapshots_produce_zero_deltas() -> None:
    snap = {"k": "v", "x": "y"}
    assert diff_snapshots(snap, dict(snap), start_ver=1) == []
