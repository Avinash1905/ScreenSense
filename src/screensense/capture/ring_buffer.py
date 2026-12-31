"""Thread-safe bounded ring buffer for retaining recent captured frames."""

from __future__ import annotations

import threading
from collections import deque
from dataclasses import dataclass

from screensense.core.models import CapturedFrame


@dataclass(frozen=True, slots=True)
class BufferStats:
    """Snapshot of ring buffer utilization and eviction counters."""

    frame_count: int
    max_frames: int
    total_bytes: int
    max_bytes: int
    pushed_total: int
    evicted_total: int

    @property
    def byte_utilization(self) -> float:
        """Fraction of byte capacity currently consumed."""
        return self.total_bytes / self.max_bytes if self.max_bytes > 0 else 0.0


class FrameRingBuffer:
    """Bounded FIFO ring buffer capped by both frame count and total payload bytes."""

    def __init__(
        self,
        max_frames: int = 120,
        *,
        max_bytes: int = 256 * 1024 * 1024,
    ) -> None:
        if max_frames <= 0:
            raise ValueError("max_frames must be positive")
        if max_bytes <= 0:
            raise ValueError("max_bytes must be positive")
        self.max_frames = max_frames
        self.max_bytes = max_bytes
        self._items: deque[CapturedFrame] = deque()
        self._total_bytes = 0
        self._pushed_total = 0
        self._evicted_total = 0
        self._lock = threading.RLock()

    def push(self, frame: CapturedFrame) -> list[CapturedFrame]:
        """Append a frame, evicting oldest entries until count and byte limits hold."""
        evicted: list[CapturedFrame] = []
        frame_size = frame.byte_size
        with self._lock:
            self._items.append(frame)
            self._total_bytes += frame_size
            self._pushed_total += 1
            while len(self._items) > self.max_frames or (
                self._total_bytes > self.max_bytes and len(self._items) > 1
            ):
                oldest = self._items.popleft()
                self._total_bytes -= oldest.byte_size
                self._evicted_total += 1
                evicted.append(oldest)
        return evicted

    def pop_oldest(self) -> CapturedFrame | None:
        """Remove and return the oldest retained frame, or None when empty."""
        with self._lock:
            if not self._items:
                return None
            frame = self._items.popleft()
            self._total_bytes -= frame.byte_size
            return frame

    def latest(self) -> CapturedFrame | None:
        """Return the most recently appended frame without removing it."""
        with self._lock:
            return self._items[-1] if self._items else None

    def oldest(self) -> CapturedFrame | None:
        """Return the oldest retained frame without removing it."""
        with self._lock:
            return self._items[0] if self._items else None

    def get_by_id(self, frame_id: str) -> CapturedFrame | None:
        """Look up a retained frame by frame_id."""
        with self._lock:
            for frame in reversed(self._items):
                if frame.frame_id == frame_id:
                    return frame
            return None

    def query_time_range(
        self,
        start_ms: int,
        end_ms: int,
        *,
        monitor_id: str | None = None,
    ) -> list[CapturedFrame]:
        """Return frames captured within [start_ms, end_ms], optionally filtered by monitor."""
        if end_ms < start_ms:
            raise ValueError("end_ms must be >= start_ms")
        with self._lock:
            return [
                frame
                for frame in self._items
                if start_ms <= frame.timestamp_ms <= end_ms
                and (monitor_id is None or frame.monitor_id == monitor_id)
            ]

    def recent(self, count: int) -> list[CapturedFrame]:
        """Return up to `count` most recent frames in chronological order."""
        if count <= 0:
            return []
        with self._lock:
            items = list(self._items)
        return items[-count:]

    def snapshot(self) -> list[CapturedFrame]:
        """Return a shallow list copy of all retained frames."""
        with self._lock:
            return list(self._items)

    def clear(self) -> int:
        """Drop all retained frames and return the number removed."""
        with self._lock:
            removed = len(self._items)
            self._items.clear()
            self._total_bytes = 0
            return removed

    def stats(self) -> BufferStats:
        """Return a snapshot of buffer capacity and eviction counters."""
        with self._lock:
            return BufferStats(
                frame_count=len(self._items),
                max_frames=self.max_frames,
                total_bytes=self._total_bytes,
                max_bytes=self.max_bytes,
                pushed_total=self._pushed_total,
                evicted_total=self._evicted_total,
            )

    def __len__(self) -> int:
        with self._lock:
            return len(self._items)
