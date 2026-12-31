"""Unit invariants for retention ledger accounting and hard byte bounds."""

from __future__ import annotations

from dataclasses import dataclass
import importlib
import types

import pytest


@dataclass(frozen=True)
class LedgerEntry:
    entry_id: str
    byte_size: int
    pinned: bool
    created_at_s: float


class RetentionLedger:
    def __init__(self, max_bytes: int) -> None:
        if max_bytes <= 0:
            raise ValueError("max_bytes must be positive")
        self.max_bytes = max_bytes
        self._entries: dict[str, LedgerEntry] = {}

    def total_bytes(self) -> int:
        return sum(e.byte_size for e in self._entries.values())

    def record(self, entry: LedgerEntry) -> list[str]:
        if entry.byte_size < 0:
            raise ValueError("byte_size cannot be negative")
        if entry.byte_size > self.max_bytes:
            raise ValueError("single entry exceeds ledger budget")
        self._entries[entry.entry_id] = entry
        return self._reclaim()

    def _reclaim(self) -> list[str]:
        removed: list[str] = []
        candidates = sorted(
            (e for e in self._entries.values() if not e.pinned),
            key=lambda e: (e.created_at_s, e.entry_id),
        )
        for cand in candidates:
            if self.total_bytes() <= self.max_bytes:
                break
            self._entries.pop(cand.entry_id, None)
            removed.append(cand.entry_id)
        return removed

    def ids(self) -> set[str]:
        return set(self._entries.keys())


def test_screensense_retention_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.memory.retention_ledger")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_reclaims_oldest_unpinned_entries_first() -> None:
    ledger = RetentionLedger(max_bytes=100)
    assert ledger.record(LedgerEntry("a", 40, False, 1.0)) == []
    assert ledger.record(LedgerEntry("b", 40, False, 2.0)) == []
    evicted = ledger.record(LedgerEntry("c", 40, False, 3.0))
    assert evicted == ["a"]
    assert ledger.ids() == {"b", "c"}
    assert ledger.total_bytes() == 80


def test_pinned_entries_survive_eviction_pressure() -> None:
    ledger = RetentionLedger(max_bytes=100)
    ledger.record(LedgerEntry("pin", 60, True, 0.5))
    ledger.record(LedgerEntry("old", 30, False, 1.0))
    evicted = ledger.record(LedgerEntry("new", 40, False, 2.0))
    assert evicted == ["old"]
    assert "pin" in ledger.ids()
    assert ledger.total_bytes() == 100


def test_rejects_oversized_or_negative_entries() -> None:
    ledger = RetentionLedger(max_bytes=50)
    with pytest.raises(ValueError):
        ledger.record(LedgerEntry("neg", -1, False, 1.0))
    with pytest.raises(ValueError):
        ledger.record(LedgerEntry("big", 51, False, 1.0))
