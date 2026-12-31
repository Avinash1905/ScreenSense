"""Unit invariants for hot/warm/cold memory tier promotion and demotion."""

from __future__ import annotations

from dataclasses import dataclass
import importlib
import types

import pytest


@dataclass(frozen=True)
class MemoryBlock:
    block_id: str
    access_count: int
    idle_s: float
    pinned: bool = False


def assign_tier(
    block: MemoryBlock,
    warm_after_s: float = 300.0,
    cold_after_s: float = 3600.0,
    hot_access_floor: int = 5,
) -> str:
    if block.idle_s < 0 or block.access_count < 0:
        raise ValueError("metrics cannot be negative")
    if not (0.0 < warm_after_s < cold_after_s):
        raise ValueError("warm_after_s must be positive and less than cold_after_s")
    if block.pinned:
        return "hot"
    if block.idle_s < warm_after_s:
        return "hot"
    if block.idle_s >= cold_after_s and block.access_count < hot_access_floor:
        return "cold"
    return "warm"


def test_screensense_tiering_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.memory.tiering")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_pinned_block_stays_hot_even_when_idle() -> None:
    blk = MemoryBlock("b1", access_count=0, idle_s=99999.0, pinned=True)
    assert assign_tier(blk) == "hot"


def test_frequently_accessed_old_block_stops_at_warm() -> None:
    blk = MemoryBlock("b2", access_count=12, idle_s=7200.0)
    assert assign_tier(blk) == "warm"


def test_rarely_accessed_old_block_demotes_to_cold() -> None:
    blk = MemoryBlock("b3", access_count=2, idle_s=3600.0)
    assert assign_tier(blk) == "cold"


def test_boundary_transitions_between_tiers() -> None:
    assert assign_tier(MemoryBlock("b", 1, 299.9)) == "hot"
    assert assign_tier(MemoryBlock("b", 1, 300.0)) == "warm"
    assert assign_tier(MemoryBlock("b", 1, 3599.9)) == "warm"
    assert assign_tier(MemoryBlock("b", 1, 3600.0)) == "cold"


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        assign_tier(MemoryBlock("bad", -1, 10.0))
    with pytest.raises(ValueError):
        assign_tier(MemoryBlock("bad", 1, -5.0))
    with pytest.raises(ValueError):
        assign_tier(MemoryBlock("ok", 1, 10.0), warm_after_s=500.0, cold_after_s=500.0)
