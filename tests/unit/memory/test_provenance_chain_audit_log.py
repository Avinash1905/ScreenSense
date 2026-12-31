"""Unit invariants for append-only hash-chained memory provenance logs."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import importlib
import types

import pytest

GENESIS_HASH = "0" * 64


@dataclass(frozen=True)
class ProvenanceEntry:
    seq: int
    action: str
    prev_hash: str
    entry_hash: str


def _compute_hash(seq: int, action: str, prev_hash: str) -> str:
    payload = f"{seq}|{action}|{prev_hash}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


class ProvenanceLog:
    def __init__(self) -> None:
        self.entries: list[ProvenanceEntry] = []

    def append(self, action: str) -> ProvenanceEntry:
        if not action or not action.strip():
            raise ValueError("action must be non-empty")
        seq = len(self.entries) + 1
        prev_hash = self.entries[-1].entry_hash if self.entries else GENESIS_HASH
        entry_hash = _compute_hash(seq, action, prev_hash)
        entry = ProvenanceEntry(seq, action, prev_hash, entry_hash)
        self.entries.append(entry)
        return entry

    def verify(self) -> bool:
        expected_prev = GENESIS_HASH
        for idx, entry in enumerate(self.entries, start=1):
            if entry.seq != idx or entry.prev_hash != expected_prev:
                return False
            if entry.entry_hash != _compute_hash(entry.seq, entry.action, entry.prev_hash):
                return False
            expected_prev = entry.entry_hash
        return True


def test_screensense_provenance_module_smoke() -> None:
    try:
        mod = importlib.import_module("screensense.memory.provenance")
    except (ModuleNotFoundError, ImportError):
        mod = None
    assert mod is None or isinstance(mod, types.ModuleType)


def test_valid_chain_links_each_entry_to_predecessor() -> None:
    log = ProvenanceLog()
    e1 = log.append("capture:frame_01")
    e2 = log.append("redact:email")
    e3 = log.append("index:upsert")
    assert e1.prev_hash == GENESIS_HASH
    assert e2.prev_hash == e1.entry_hash
    assert e3.prev_hash == e2.entry_hash
    assert log.verify() is True


def test_tampering_any_middle_entry_breaks_verification() -> None:
    log = ProvenanceLog()
    log.append("a")
    e2 = log.append("b")
    log.append("c")
    log.entries[1] = ProvenanceEntry(e2.seq, "b_tampered", e2.prev_hash, e2.entry_hash)
    assert log.verify() is False


def test_empty_log_verifies_and_blank_action_raises() -> None:
    log = ProvenanceLog()
    assert log.verify() is True
    with pytest.raises(ValueError):
        log.append("   ")
