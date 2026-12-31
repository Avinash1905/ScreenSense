"""Frame compression metadata ledger for accounting and retention tracking."""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class CompressionCodec(str, Enum):
    """Supported frame compression codecs recorded in the ledger."""

    RAW = "raw"
    PNG = "png"
    WEBP = "webp"
    JPEG = "jpeg"
    ZSTD = "zstd"


@dataclass(slots=True)
class FrameLedgerEntry:
    """Metadata record for a persisted or buffered captured frame."""

    frame_id: str
    session_id: str
    monitor_id: str
    timestamp_ms: int
    raw_bytes: int
    compressed_bytes: int
    codec: CompressionCodec
    content_hash: str
    storage_uri: str | None = None
    pinned: bool = False
    deleted: bool = False
    tags: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.raw_bytes < 0 or self.compressed_bytes < 0:
            raise ValueError("Byte counts must be non-negative")

    @property
    def compression_ratio(self) -> float:
        """Ratio of raw bytes to compressed bytes."""
        if self.compressed_bytes == 0:
            return 0.0
        return self.raw_bytes / self.compressed_bytes

    def to_dict(self) -> dict[str, Any]:
        """Serialize entry into a JSON-compatible dictionary."""
        return {
            "frame_id": self.frame_id,
            "session_id": self.session_id,
            "monitor_id": self.monitor_id,
            "timestamp_ms": self.timestamp_ms,
            "raw_bytes": self.raw_bytes,
            "compressed_bytes": self.compressed_bytes,
            "codec": self.codec.value,
            "content_hash": self.content_hash,
            "storage_uri": self.storage_uri,
            "pinned": self.pinned,
            "deleted": self.deleted,
            "tags": dict(self.tags),
        }


@dataclass(frozen=True, slots=True)
class LedgerStats:
    """Aggregated accounting statistics across active ledger entries."""

    active_frames: int
    deleted_frames: int
    pinned_frames: int
    total_raw_bytes: int
    total_compressed_bytes: int
    by_codec: dict[str, int]

    @property
    def overall_ratio(self) -> float:
        """Aggregate compression ratio across active frames."""
        if self.total_compressed_bytes == 0:
            return 0.0
        return self.total_raw_bytes / self.total_compressed_bytes


class FrameMetadataLedger:
    """Thread-safe in-memory ledger cataloging compressed frame artifacts."""

    def __init__(self) -> None:
        self._entries: dict[str, FrameLedgerEntry] = {}
        self._lock = threading.RLock()

    def register(self, entry: FrameLedgerEntry) -> None:
        """Insert or replace a frame metadata entry."""
        with self._lock:
            self._entries[entry.frame_id] = entry

    def get(self, frame_id: str) -> FrameLedgerEntry | None:
        """Fetch an entry by frame_id."""
        with self._lock:
            return self._entries.get(frame_id)

    def set_pinned(self, frame_id: str, pinned: bool) -> bool:
        """Mark or unmark a frame as pinned against automatic retention purging."""
        with self._lock:
            entry = self._entries.get(frame_id)
            if entry is None or entry.deleted:
                return False
            entry.pinned = pinned
            return True

    def mark_deleted(self, frame_id: str) -> bool:
        """Soft-delete a frame entry and return True if its state changed."""
        with self._lock:
            entry = self._entries.get(frame_id)
            if entry is None or entry.deleted:
                return False
            entry.deleted = True
            return True

    def active_entries(self, *, session_id: str | None = None) -> list[FrameLedgerEntry]:
        """Return non-deleted entries sorted chronologically by timestamp_ms."""
        with self._lock:
            items = [
                e
                for e in self._entries.values()
                if not e.deleted and (session_id is None or e.session_id == session_id)
            ]
        items.sort(key=lambda e: (e.timestamp_ms, e.frame_id))
        return items

    def find_by_hash(self, content_hash: str) -> list[FrameLedgerEntry]:
        """Find all active entries matching a content digest."""
        with self._lock:
            return [
                e
                for e in self._entries.values()
                if not e.deleted and e.content_hash == content_hash
            ]

    def stats(self) -> LedgerStats:
        """Compute aggregate size and codec distribution stats."""
        by_codec: dict[str, int] = {}
        active = 0
        deleted = 0
        pinned = 0
        raw_total = 0
        comp_total = 0
        with self._lock:
            for entry in self._entries.values():
                if entry.deleted:
                    deleted += 1
                    continue
                active += 1
                if entry.pinned:
                    pinned += 1
                raw_total += entry.raw_bytes
                comp_total += entry.compressed_bytes
                key = entry.codec.value
                by_codec[key] = by_codec.get(key, 0) + 1
        return LedgerStats(
            active_frames=active,
            deleted_frames=deleted,
            pinned_frames=pinned,
            total_raw_bytes=raw_total,
            total_compressed_bytes=comp_total,
            by_codec=by_codec,
        )

    def export_json(self, *, include_deleted: bool = False) -> str:
        """Serialize ledger records to a formatted JSON string."""
        with self._lock:
            rows = [
                entry.to_dict()
                for entry in self._entries.values()
                if include_deleted or not entry.deleted
            ]
        rows.sort(key=lambda r: (r["timestamp_ms"], r["frame_id"]))
        return json.dumps(rows, indent=2, sort_keys=True)
