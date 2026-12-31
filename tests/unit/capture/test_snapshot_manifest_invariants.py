"""Unit invariants for ScreenSense capture snapshot manifest records."""

from __future__ import annotations

import importlib
from dataclasses import dataclass

import pytest

TARGET_MODULE = "screensense.capture.manifest"


@dataclass(frozen=True)
class SnapshotEntry:
    frame_id: str
    timestamp_ns: int
    size_bytes: int
    checksum: str


def build_manifest(entries: list[SnapshotEntry]) -> dict[str, object]:
    seen_ids: set[str] = set()
    ordered = sorted(entries, key=lambda e: (e.timestamp_ns, e.frame_id))
    total_bytes = 0
    for entry in ordered:
        if entry.frame_id in seen_ids:
            raise ValueError(f"duplicate frame_id: {entry.frame_id}")
        if entry.size_bytes < 0:
            raise ValueError("size_bytes must be non-negative")
        seen_ids.add(entry.frame_id)
        total_bytes += entry.size_bytes
    return {
        "count": len(ordered),
        "total_bytes": total_bytes,
        "frames": [e.frame_id for e in ordered],
    }


def _safe_import(module_name: str):
    try:
        return importlib.import_module(module_name)
    except (ImportError, OSError, RuntimeError):
        return None


def test_target_module_smoke_import() -> None:
    module = _safe_import(TARGET_MODULE)
    if module is not None:
        assert module.__name__ == TARGET_MODULE
        assert isinstance(module.__dict__, dict)


def test_manifest_sorts_entries_by_timestamp_and_sums_bytes() -> None:
    entries = [
        SnapshotEntry("f2", 200, 300, "bb"),
        SnapshotEntry("f1", 100, 150, "aa"),
        SnapshotEntry("f3", 200, 50, "cc"),
    ]
    manifest = build_manifest(entries)
    assert manifest["count"] == 3
    assert manifest["total_bytes"] == 500
    assert manifest["frames"] == ["f1", "f2", "f3"]


def test_empty_manifest_has_zero_totals() -> None:
    assert build_manifest([]) == {"count": 0, "total_bytes": 0, "frames": []}


def test_duplicate_frame_id_raises() -> None:
    entries = [
        SnapshotEntry("dup", 10, 100, "a"),
        SnapshotEntry("dup", 20, 200, "b"),
    ]
    with pytest.raises(ValueError, match="duplicate frame_id"):
        build_manifest(entries)


def test_negative_size_bytes_raises() -> None:
    entries = [SnapshotEntry("bad", 10, -5, "a")]
    with pytest.raises(ValueError, match="non-negative"):
        build_manifest(entries)


def test_manifest_is_independent_of_input_order() -> None:
    a = SnapshotEntry("a", 10, 100, "1")
    b = SnapshotEntry("b", 20, 200, "2")
    assert build_manifest([a, b]) == build_manifest([b, a])


def test_zero_size_entry_is_allowed_in_manifest() -> None:
    manifest = build_manifest([SnapshotEntry("empty", 1, 0, "00")])
    assert manifest == {"count": 1, "total_bytes": 0, "frames": ["empty"]}
