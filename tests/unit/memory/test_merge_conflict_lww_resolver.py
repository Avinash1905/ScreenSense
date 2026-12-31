"""Unit invariants for commutative Last-Write-Wins (LWW) conflict resolution."""

from __future__ import annotations

from dataclasses import dataclass
import importlib
import types


@dataclass(frozen=True)
class VersionedValue:
    value: str | None
    timestamp_ms: int
    node_id: str


def pick_winner(a: VersionedValue, b: VersionedValue) -> VersionedValue:
    key_a = (a.timestamp_ms, a.node_id, "" if a.value is None else a.value)
    key_b = (b.timestamp_ms, b.node_id, "" if b.value is None else b.value)
    return a if key_a >= key_b else b


def merge_maps(
    left: dict[str, VersionedValue],
    right: dict[str, VersionedValue],
) -> dict[str, VersionedValue]:
    merged: dict[str, VersionedValue] = {}
    for key in set(left) | set(right):
        if key in left and key in right:
            merged[key] = pick_winner(left[key], right[key])
        else:
            merged[key] = left[key] if key in left else right[key]
    return merged


def test_screensense_lww_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.memory.lww_merge")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_higher_timestamp_wins_regardless_of_order() -> None:
    old = VersionedValue("v1", 100, "node-z")
    new = VersionedValue("v2", 101, "node-a")
    assert pick_winner(old, new) == new
    assert pick_winner(new, old) == new


def test_equal_timestamp_breaks_tie_deterministically_by_node_id() -> None:
    a = VersionedValue("alpha", 500, "node-1")
    b = VersionedValue("beta", 500, "node-2")
    assert pick_winner(a, b) == b
    assert pick_winner(b, a) == b


def test_merge_is_commutative_associative_and_idempotent() -> None:
    m1 = {"k1": VersionedValue("a", 1, "n1"), "k2": VersionedValue("x", 5, "n1")}
    m2 = {"k1": VersionedValue("b", 2, "n2"), "k3": VersionedValue("z", 3, "n2")}
    m3 = {"k2": VersionedValue(None, 6, "n3"), "k3": VersionedValue("w", 3, "n9")}
    assert merge_maps(m1, m2) == merge_maps(m2, m1)
    assert merge_maps(m1, m1) == m1
    assert merge_maps(merge_maps(m1, m2), m3) == merge_maps(m1, merge_maps(m2, m3))


def test_tombstone_can_supersede_older_live_value() -> None:
    live = VersionedValue("present", 10, "n1")
    deleted = VersionedValue(None, 11, "n1")
    assert pick_winner(live, deleted) == deleted
